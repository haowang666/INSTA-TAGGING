import streamlit as st
import ig_tagging
import time
import pandas as pd
import io

# Page Config
st.set_page_config(page_title="IG Tagging Tool", layout="wide")
st.title("Instagram Tagging Extractor")

# Common Configuration (Sidebar)
with st.sidebar:
    st.header("Settings")
    cookie_input = st.text_input("Cookie (Optional)", type="password", help="Use this for accessing private or restricted content.")
    timeout_input = st.number_input("Timeout (seconds)", value=20, min_value=5, max_value=60)
    
    st.markdown("---")
    st.markdown("### About")
    st.markdown("Enter an Instagram post URL to extract tagged user information.")

# Tabs: Single vs Batch
tab1, tab2 = st.tabs(["Single URL", "Batch Processing"])

# --- Single URL Logic ---
with tab1:
    st.header("Single URL Extraction")
    with st.form("single_form"):
        url = st.text_input("Post URL", placeholder="https://www.instagram.com/p/...")
        submitted = st.form_submit_button("Extract")

    if submitted and url:
        with st.spinner("Extracting..."):
            try:
                t0 = time.time()
                result = ig_tagging.fetch_tagging(
                    url, 
                    cookie=cookie_input.strip() if cookie_input else None, 
                    timeout_s=timeout_input, 
                    debug_json_path=None
                )
                elapsed = time.time() - t0
                
                st.success(f"Success! Elapsed: {elapsed:.2f}s")
                
                col1, col2 = st.columns([1, 2])
                with col1:
                    st.subheader("Basic Info")
                    st.markdown(f"**Shortcode**: `{result['shortcode']}`")
                    st.markdown(f"**Media ID**: `{result.get('media_id', 'N/A')}`")
                    st.markdown(f"**Tag Count**: `{result['tagged_user_count']}`")
                    st.markdown(f"[View Post]({result['post_url']})")
                    
                with col2:
                    st.subheader("Tagged Users")
                    tagged_users = result.get("tagged_users", [])
                    if tagged_users:
                        df = pd.DataFrame(tagged_users)
                        st.dataframe(
                            df,
                            column_config={
                                "profile_pic_url": st.column_config.ImageColumn("Avatar"),
                                "username": "Username",
                                "full_name": "Full Name",
                                "user_id": "User ID"
                            },
                            use_container_width=True
                        )
                    else:
                        st.info("No users tagged in this post.")
                
                with st.expander("View Full JSON"):
                    st.json(result)
                
            except Exception as e:
                st.error(f"Extraction failed: {e}")

# --- Batch Processing Logic ---
with tab2:
    st.header("Batch URL Extraction")
    st.markdown("Enter multiple URLs (one per line) or upload a file containing URLs.")
    
    col_input1, col_input2 = st.columns(2)
    with col_input1:
        text_urls = st.text_area("Input URLs (One per line)", height=200)
    with col_input2:
        uploaded_file = st.file_uploader("Upload File (TXT/CSV)", type=["txt", "csv"])
    
    start_batch = st.button("Start Batch Extraction", type="primary")

    if start_batch:
        urls_to_process = []
        
        # Process text area input
        if text_urls:
            urls_to_process.extend([u.strip() for u in text_urls.split('\n') if u.strip()])
            
        # Process file upload
        if uploaded_file:
            stringio = io.StringIO(uploaded_file.getvalue().decode("utf-8"))
            file_lines = stringio.readlines()
            # Assuming one URL per line or simple CSV structure
            for line in file_lines:
                clean_line = line.strip()
                if clean_line and "instagram.com" in clean_line:
                    urls_to_process.append(clean_line)

        # Deduplicate
        urls_to_process = list(set(urls_to_process))
        
        if not urls_to_process:
            st.warning("No valid URLs found. Please enter or upload URLs.")
        else:
            st.info(f"Found {len(urls_to_process)} URLs. Processing...")
            
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            all_results = []
            errors = []
            
            for i, target_url in enumerate(urls_to_process):
                status_text.text(f"Processing ({i+1}/{len(urls_to_process)}): {target_url}")
                try:
                    res = ig_tagging.fetch_tagging(
                        target_url,
                        cookie=cookie_input.strip() if cookie_input else None,
                        timeout_s=timeout_input,
                        debug_json_path=None
                    )
                    # Flatten tagged_users
                    users = res.get("tagged_users", [])
                    if not users:
                        # Record even if no tags found
                        all_results.append({
                            "input_url": target_url,
                            "shortcode": res.get("shortcode"),
                            "tag_count": 0,
                            "username": None,
                            "user_id": None,
                            "full_name": None,
                            "profile_pic_url": None,
                            "status": "success"
                        })
                    else:
                        for u in users:
                            all_results.append({
                                "input_url": target_url,
                                "shortcode": res.get("shortcode"),
                                "tag_count": res.get("tagged_user_count"),
                                "username": u.get("username"),
                                "user_id": u.get("user_id"),
                                "full_name": u.get("full_name"),
                                "profile_pic_url": u.get("profile_pic_url"),
                                "status": "success"
                            })
                            
                except Exception as e:
                    errors.append({"url": target_url, "error": str(e)})
                    all_results.append({
                        "input_url": target_url,
                        "shortcode": None,
                        "tag_count": None,
                        "username": None,
                        "user_id": None,
                        "full_name": None,
                        "profile_pic_url": None,
                        "status": f"error: {str(e)}"
                    })
                
                # Update progress
                progress_bar.progress((i + 1) / len(urls_to_process))
                # Sleep to avoid rate limiting
                time.sleep(1) 
            
            status_text.text("Processing Complete!")
            
            # Show results
            if all_results:
                df_res = pd.DataFrame(all_results)
                st.subheader("Batch Results Summary")
                st.dataframe(
                    df_res,
                    column_config={
                        "profile_pic_url": st.column_config.ImageColumn("Avatar"),
                    },
                    use_container_width=True
                )
                
                # Download button
                csv = df_res.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="Download Results CSV",
                    data=csv,
                    file_name="ig_tagging_results.csv",
                    mime="text/csv",
                )
            
            if errors:
                with st.expander("View Failed URLs"):
                    for err in errors:
                        st.error(f"{err['url']}: {err['error']}")
