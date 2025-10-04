from __future__ import print_function
import os
import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Drive + Sheets scopes
SCOPES = [
    'https://www.googleapis.com/auth/drive',
    'https://www.googleapis.com/auth/spreadsheets'
]

SHEET_NAME = "crop_analysis"

def authenticate():
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                'client_secret.json', SCOPES)
            creds = flow.run_local_server(port=8080)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return creds

def get_today_folder_id(service):
    """Find folder named by today's date (dd-mm-yy)"""
    today = datetime.datetime.today().strftime("%d-%m-%y")
    query = f"mimeType='application/vnd.google-apps.folder' and name='{today}'"
    results = service.files().list(q=query, fields="files(id, name)").execute()
    folders = results.get('files', [])
    if not folders:
        raise FileNotFoundError(f"No folder found for {today}")
    return folders[0]['id'], today

def list_images_in_folder(service, folder_id):
    """List all image files in a given folder"""
    query = f"'{folder_id}' in parents and mimeType contains 'image/'"
    results = service.files().list(q=query, fields="files(id, name)").execute()
    return results.get('files', [])

def get_or_create_sheet(creds):
    """Find or create crop_analysis sheet"""
    sheets_service = build('sheets', 'v4', credentials=creds)

    # Check if sheet already exists in Drive
    drive_service = build('drive', 'v3', credentials=creds)
    query = f"mimeType='application/vnd.google-apps.spreadsheet' and name='{SHEET_NAME}'"
    results = drive_service.files().list(q=query, fields="files(id, name)").execute()
    sheets = results.get('files', [])

    if sheets:
        sheet_id = sheets[0]['id']
        print(f"Found existing sheet: https://docs.google.com/spreadsheets/d/{sheet_id}")
    else:
        # Create new sheet
        spreadsheet = {'properties': {'title': SHEET_NAME}}
        sheet = sheets_service.spreadsheets().create(
            body=spreadsheet, fields='spreadsheetId').execute()
        sheet_id = sheet.get('spreadsheetId')
        print(f"Created new sheet: https://docs.google.com/spreadsheets/d/{sheet_id}")

        # Add headers
        headers = [["timestamp", "batch_no", "img_name", "img_path",
                    "ripeness_status", "disease_status", "disease_stage", "harvest_to_be"]]
        sheets_service.spreadsheets().values().update(
            spreadsheetId=sheet_id,
            range="Sheet1!A1",
            valueInputOption="RAW",
            body={'values': headers}
        ).execute()

    return sheet_id

def append_to_sheet(creds, sheet_id, rows):
    """Append rows to Google Sheet"""
    sheets_service = build('sheets', 'v4', credentials=creds)
    sheets_service.spreadsheets().values().append(
        spreadsheetId=sheet_id,
        range="Sheet1!A1",
        valueInputOption="RAW",
        insertDataOption="INSERT_ROWS",
        body={'values': rows}
    ).execute()
    print(f"Appended {len(rows)} rows.")

if __name__ == '__main__':
    creds = authenticate()
    drive_service = build('drive', 'v3', credentials=creds)

    try:
        folder_id, batch_no = get_today_folder_id(drive_service)
        print(f"Today's folder found: {folder_id}")
        images = list_images_in_folder(drive_service, folder_id)

        if not images:
            print("No images found in today's folder.")
        else:
            sheet_id = get_or_create_sheet(creds)

            # Prepare rows
            rows = []
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for f in images:
                file_link = f"https://drive.google.com/uc?id={f['id']}"
                rows.append([timestamp, batch_no, f['name'], file_link,
                             "", "", "", ""])  # placeholders

            append_to_sheet(creds, sheet_id, rows)

    except FileNotFoundError as e:
        print(e)
