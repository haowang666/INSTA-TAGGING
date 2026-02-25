import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


class FetchError(Exception):
    pass


def _normalize_post_url(url: str) -> dict:
    parsed = urllib.parse.urlparse(url.strip())
    if not parsed.scheme:
        parsed = urllib.parse.urlparse("https://" + url.strip())
    if parsed.netloc.endswith("instagram.com") is False and parsed.netloc.endswith("www.instagram.com") is False:
        raise ValueError("Not an instagram.com domain")

    path = parsed.path or ""
    m = re.search(r"/p/([A-Za-z0-9_-]+)/?", path)
    if not m:
        raise ValueError("Only supports /p/<shortcode>/ post URLs")

    shortcode = m.group(1)
    canonical = f"https://www.instagram.com/p/{shortcode}/"
    return {"shortcode": shortcode, "post_url": canonical}


def _http_get(
    url: str,
    cookie: str | None,
    timeout_s: int,
    extra_headers: dict[str, str] | None = None,
) -> tuple[bytes, str | None]:
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    if cookie:
        headers["Cookie"] = cookie
    if extra_headers:
        headers.update(extra_headers)

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read()
            content_type = resp.headers.get("Content-Type")
            return body, content_type
    except urllib.error.HTTPError as e:
        body = e.read() if hasattr(e, "read") else b""
        raise FetchError(f"HTTP {e.code} {e.reason} url={url} body={body[:200]!r}") from e
    except urllib.error.URLError as e:
        raise FetchError(f"Network error url={url} err={e}") from e


def _try_fetch_json_endpoint(post_url: str, cookie: str | None, timeout_s: int) -> dict | None:
    parsed = urllib.parse.urlparse(post_url)
    query = urllib.parse.parse_qs(parsed.query)
    query["__a"] = ["1"]
    query["__d"] = ["dis"]
    json_url = urllib.parse.urlunparse(
        parsed._replace(query=urllib.parse.urlencode(query, doseq=True))
    )
    try:
        body, _ = _http_get(json_url, cookie=cookie, timeout_s=timeout_s)
    except FetchError:
        return None
    text = body.decode("utf-8", errors="replace").strip()
    if not text.startswith("{"):
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _extract_next_data(html: str) -> dict | None:
    m = re.search(
        r'<script[^>]+id="__NEXT_DATA__"[^>]*>(?P<json>[\s\S]*?)</script>',
        html,
        re.IGNORECASE,
    )
    if not m:
        return None
    raw = m.group("json").strip()
    if not raw.startswith("{"):
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _extract_app_id(html: str) -> str | None:
    m = re.search(r'"appId"\s*:\s*"(?P<id>\d+)"', html)
    return m.group("id") if m else None


def _extract_lsd(html: str) -> str | None:
    m = re.search(r'"LSD"\s*,\s*\[\]\s*,\s*\{"token"\s*:\s*"(?P<t>[^"]+)"', html)
    return m.group("t") if m else None


def _extract_doc_id_and_variables(html: str, shortcode: str) -> tuple[str, dict] | None:
    # 遍历所有 queryName 为 PolarisPostRootQuery 的位置
    for m in re.finditer(r'"queryName":"PolarisPostRootQuery"', html):
        # 假设相关信息在之前的 1000 个字符内
        end_idx = m.end()
        start_idx = max(0, m.start() - 1000)
        chunk = html[start_idx:end_idx]

        # 查找该片段内所有的 queryID 和 variables
        qid_ms = list(re.finditer(r'"queryID":"(\d+)"', chunk))
        vars_ms = list(re.finditer(r'"variables":(\{[^\}]+\})', chunk))

        if not qid_ms or not vars_ms:
            continue

        # 取最后一个匹配，因为它是最靠近 queryName 的
        # 注意：这里假设 queryID 和 variables 都在 chunk 里，且属于同一个 query 对象
        qid = qid_ms[-1].group(1)
        vars_txt = vars_ms[-1].group(1)

        try:
            vars_obj = json.loads(vars_txt)
        except json.JSONDecodeError:
            continue

        if vars_obj.get("shortcode") == shortcode:
            return qid, vars_obj

    return None


def _perform_graphql_query(
    doc_id: str,
    variables: dict,
    referer: str,
    app_id: str | None,
    lsd: str | None,
    cookie: str | None,
    timeout_s: int,
) -> dict | None:
    qs = {
        "doc_id": doc_id,
        "variables": json.dumps(variables, separators=(",", ":")),
    }
    gql_url = "https://www.instagram.com/graphql/query/?" + urllib.parse.urlencode(qs)

    extra_headers: dict[str, str] = {"Accept": "application/json", "Referer": referer}
    if app_id:
        extra_headers["X-IG-App-ID"] = app_id
    if lsd:
        extra_headers["X-FB-LSD"] = lsd

    try:
        body2, _ = _http_get(
            gql_url,
            cookie=cookie,
            timeout_s=timeout_s,
            extra_headers=extra_headers,
        )
    except FetchError:
        return None

    text = body2.decode("utf-8", errors="replace").strip()
    if not text.startswith("{"):
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _walk(obj):
    stack = [obj]
    while stack:
        cur = stack.pop()
        yield cur
        if isinstance(cur, dict):
            for v in cur.values():
                stack.append(v)
        elif isinstance(cur, list):
            for v in cur:
                stack.append(v)


def _extract_media_from_any(obj: object) -> dict | None:
    for node in _walk(obj):
        if not isinstance(node, dict):
            continue
        web_info = node.get("xdt_api__v1__media__shortcode__web_info")
        if isinstance(web_info, dict):
            items = web_info.get("items")
            if isinstance(items, list) and items and isinstance(items[0], dict):
                return items[0]
        if isinstance(node.get("xdt_shortcode_media"), dict):
            return node["xdt_shortcode_media"]
        if isinstance(node.get("shortcode_media"), dict):
            return node["shortcode_media"]
        graphql = node.get("graphql")
        if isinstance(graphql, dict) and isinstance(graphql.get("shortcode_media"), dict):
            return graphql["shortcode_media"]
        data = node.get("data")
        if isinstance(data, dict):
            if isinstance(data.get("xdt_shortcode_media"), dict):
                return data["xdt_shortcode_media"]
            if isinstance(data.get("shortcode_media"), dict):
                return data["shortcode_media"]
    return None


def _extract_tagged_users(media: dict) -> list[dict]:
    out: list[dict] = []

    edge = media.get("edge_media_to_tagged_user")
    if isinstance(edge, dict):
        edges = edge.get("edges")
        if isinstance(edges, list):
            for e in edges:
                node = e.get("node") if isinstance(e, dict) else None
                if not isinstance(node, dict):
                    continue
                user = node.get("user")
                if not isinstance(user, dict):
                    continue
                out.append(
                    {
                        "user_id": user.get("id"),
                        "username": user.get("username"),
                        "full_name": user.get("full_name"),
                        "profile_pic_url": user.get("profile_pic_url"),
                    }
                )

    tagged_users = media.get("tagged_users")
    if isinstance(tagged_users, list):
        for tu in tagged_users:
            if not isinstance(tu, dict):
                continue
            user = tu.get("user")
            if isinstance(user, dict):
                out.append(
                    {
                        "user_id": user.get("id"),
                        "username": user.get("username"),
                        "full_name": user.get("full_name"),
                        "profile_pic_url": user.get("profile_pic_url"),
                    }
                )

    usertags = media.get("usertags")
    if isinstance(usertags, dict):
        tagged_in = usertags.get("in")
        if isinstance(tagged_in, list):
            for t in tagged_in:
                if not isinstance(t, dict):
                    continue
                user = t.get("user")
                if not isinstance(user, dict):
                    continue
                out.append(
                    {
                        "user_id": user.get("pk") or user.get("id"),
                        "username": user.get("username"),
                        "full_name": user.get("full_name"),
                        "profile_pic_url": user.get("profile_pic_url"),
                    }
                )

    carousel = media.get("carousel_media")
    if isinstance(carousel, list):
        for item in carousel:
            if not isinstance(item, dict):
                continue
            usertags = item.get("usertags")
            if not isinstance(usertags, dict):
                continue
            tagged_in = usertags.get("in")
            if not isinstance(tagged_in, list):
                continue
            for t in tagged_in:
                if not isinstance(t, dict):
                    continue
                user = t.get("user")
                if not isinstance(user, dict):
                    continue
                out.append(
                    {
                        "user_id": user.get("pk") or user.get("id"),
                        "username": user.get("username"),
                        "full_name": user.get("full_name"),
                        "profile_pic_url": user.get("profile_pic_url"),
                    }
                )

    deduped: list[dict] = []
    seen: set[str] = set()
    for u in out:
        key = (u.get("user_id") or "") + "|" + (u.get("username") or "")
        if key == "|":
            continue
        if key in seen:
            continue
        seen.add(key)
        deduped.append(u)
    return deduped


def fetch_tagging(post_url: str, cookie: str | None, timeout_s: int, debug_json_path: str | None) -> dict:
    normalized = _normalize_post_url(post_url)
    canonical = normalized["post_url"]
    shortcode = normalized["shortcode"]

    json_obj = _try_fetch_json_endpoint(canonical, cookie=cookie, timeout_s=timeout_s)
    media = _extract_media_from_any(json_obj) if json_obj is not None else None

    if media is None:
        # 获取 HTML 页面
        body, _ = _http_get(
            canonical,
            cookie=cookie,
            timeout_s=timeout_s,
            extra_headers={"Accept": "text/html,*/*;q=0.8"},
        )
        html = body.decode("utf-8", errors="replace")

        # 尝试从 HTML 内嵌数据提取
        next_data = _extract_next_data(html)
        media = _extract_media_from_any(next_data) if next_data is not None else None

        # 尝试 GraphQL 查询
        if media is None:
            doc = _extract_doc_id_and_variables(html, shortcode=shortcode)
            if doc:
                doc_id, variables = doc
                app_id = _extract_app_id(html)
                lsd = _extract_lsd(html)
                gql_obj = _perform_graphql_query(
                    doc_id, variables, canonical, app_id, lsd, cookie, timeout_s
                )
                media = _extract_media_from_any(gql_obj) if gql_obj is not None else None

    if media is None:
        raise FetchError("Parse failed: Could not locate media structure in page data")

    if debug_json_path:
        with open(debug_json_path, "w", encoding="utf-8") as f:
            json.dump(media, f, ensure_ascii=False, indent=2)

    tagged = _extract_tagged_users(media)
    return {
        "post_url": canonical,
        "shortcode": normalized["shortcode"],
        "media_id": media.get("id"),
        "media_pk": media.get("pk"),
        "tagged_users": tagged,
        "tagged_user_count": len(tagged),
    }


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="ig_tagging.py")
    p.add_argument("url", help="Instagram Post URL (/p/<shortcode>/)")
    p.add_argument("--cookie", default=None, help="Login Cookie (Optional)")
    p.add_argument("--timeout", type=int, default=20, help="Request Timeout (seconds)")
    p.add_argument("--pretty", action="store_true", help="Format JSON output")
    p.add_argument("--debug-json", default=None, help="Save parsed media JSON to file")
    return p.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv)
    try:
        t0 = time.time()
        result = fetch_tagging(
            args.url,
            cookie=args.cookie,
            timeout_s=args.timeout,
            debug_json_path=args.debug_json,
        )
        result["elapsed_ms"] = int((time.time() - t0) * 1000)
        if args.pretty:
            sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        else:
            sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
        return 0
    except Exception as e:
        sys.stderr.write(f"ERROR: {e}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
