"""
AutoClip AI — YouTube Shorts Uploader
Generic multi-channel uploader with auto-generated SEO metadata.
Supports any output folder and any number of clips.
"""
import os
import sys
import argparse
from pathlib import Path
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CLIENT_SECRETS_FILE = "client_secret.json"


def generate_metadata(filename: str) -> dict:
    """
    Auto-generates viral SEO metadata from the clip filename.
    Override by placing a metadata.json alongside your clips.
    """
    clean_name = filename.replace(".mp4", "").replace("_", " ").title()
    return {
        "title": f"{clean_name} 🔥 #shorts",
        "description": (
            f"{clean_name}\n\n"
            "Drop a LIKE and SUBSCRIBE for daily highlights! 🔔\n\n"
            "#shorts #viral #highlights"
        ),
        "tags": ["shorts", "viral", "highlights", "clips"],
        "pinned_comment": "Drop a LIKE if you enjoyed this! 🔥 Subscribe for daily clips! 🔔"
    }


def get_authenticated_service(channel_name="default"):
    """Authenticates the user for a specific channel and returns the YouTube service."""
    token_file = f"youtube_token_{channel_name}.json"
    if not os.path.exists(token_file) and channel_name == "default":
        token_file = "youtube_token.json"

    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)
    
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CLIENT_SECRETS_FILE):
                print(f"\n[ERROR] '{CLIENT_SECRETS_FILE}' not found!")
                print("Create a Google Cloud project with YouTube Data API v3 enabled,")
                print("download the OAuth 2.0 client secret JSON, and save it as 'client_secret.json'.")
                sys.exit(1)
            print(f"\nAuthenticating channel profile: '{channel_name}'...")
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        
        with open(token_file, "w") as token:
            token.write(creds.to_json())
            
    return build("youtube", "v3", credentials=creds)


def upload_clip(youtube, file_path, privacy_status="public"):
    """Uploads a single clip to YouTube with auto-generated metadata."""
    filename = os.path.basename(file_path)
    meta = generate_metadata(filename)

    body = {
        "snippet": {
            "title": meta["title"][:100],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": "20"  # Gaming
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False
        }
    }

    # 2MB chunks for live progress updates
    chunk_size = 2 * 1024 * 1024
    media = MediaFileUpload(str(file_path), chunksize=chunk_size, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part=",".join(body.keys()), body=body, media_body=media)

    print(f"\n==================================================")
    print(f"🎬 Uploading file : {filename}")
    print(f"📌 Title          : {meta['title']}")
    print(f"🔒 Privacy        : {privacy_status.upper()}")
    print(f"==================================================")

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"⏳ Upload progress : {int(status.progress() * 100)}%")

    video_id = response.get("id")
    video_url = f"https://youtu.be/{video_id}"
    print(f"\n🚀 SUCCESS! Video is LIVE: {video_url}")
    print(f"\n💬 COPY & PIN THIS COMMENT ON YOUR SHORT:")
    print(f"--------------------------------------------------")
    print(f"{meta.get('pinned_comment')}")
    print(f"--------------------------------------------------\n")
    return video_id


def main():
    parser = argparse.ArgumentParser(description="AutoClip AI — YouTube Shorts Uploader")
    parser.add_argument("--file", help="Direct path to an MP4 video file to upload")
    parser.add_argument("--clip", help="Clip number (1-based index) or 'all' to upload all clips", default="1")
    parser.add_argument("--channel", help="Channel profile name (maps to youtube_token_<name>.json)", default="default")
    parser.add_argument("--folder", help="Subfolder inside shorts_output/ containing clips", default="autoclip")
    parser.add_argument("--privacy", help="public, private, or unlisted", default="public")
    args = parser.parse_args()

    youtube = get_authenticated_service(channel_name=args.channel)

    if args.file:
        target_path = Path(args.file)
        if target_path.exists():
            upload_clip(youtube, target_path, privacy_status=args.privacy)
            return
        else:
            print(f"[ERROR] Specified file not found: {args.file}")
            return

    folder = Path(f"shorts_output/{args.folder}")
    clips = sorted(list(folder.glob("*.mp4")))

    if not clips and args.folder == "autoclip":
        # Check if clips exist in any subfolder under shorts_output
        subfolders = [d for d in Path("shorts_output").iterdir() if d.is_dir() and list(d.glob("*.mp4"))]
        if subfolders:
            # Default to the most populated or speed_gta6_final folder if available
            gta_folder = next((d for d in subfolders if "speed_gta6" in d.name), subfolders[0])
            folder = gta_folder
            clips = sorted(list(folder.glob("*.mp4")))
            print(f"[INFO] Using clips from folder: '{folder.name}' ({len(clips)} clips found)")

    if not clips:
        print(f"[ERROR] No clips found in {folder}")
        subfolders = [d.name for d in Path("shorts_output").iterdir() if d.is_dir() and list(d.glob("*.mp4"))]
        if subfolders:
            print(f"Available folders with clips: {subfolders}")
            print(f"Use: --folder <name>, e.g. --folder {subfolders[0]}")
        return

    # Check for direct clip number match (e.g., clip_10_*.mp4)
    target = None
    if args.clip.lower() != "all":
        # First try exact filename pattern like clip_10_ or clip10
        matching = [c for c in clips if f"clip_{int(args.clip):02d}_" in c.name or f"clip_{args.clip}_" in c.name or f"clip{args.clip}" in c.name]
        if matching:
            target = matching[0]

    if args.clip.lower() == "all":
        print(f"Starting batch upload for ALL {len(clips)} clips from '{folder.name}' as {args.privacy.upper()}...")
        for c in clips:
            upload_clip(youtube, c, privacy_status=args.privacy)
    elif target:
        upload_clip(youtube, target, privacy_status=args.privacy)
    else:
        try:
            idx = int(args.clip) - 1
            if 0 <= idx < len(clips):
                target = clips[idx]
                upload_clip(youtube, target, privacy_status=args.privacy)
            else:
                print(f"[ERROR] Clip index {args.clip} out of range (1-{len(clips)})")
        except ValueError:
            print("[ERROR] Please provide a valid clip number (e.g. --clip 1) or 'all'")


if __name__ == "__main__":
    main()
