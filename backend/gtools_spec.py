"""Google Workspace tool specs (kind, sensitive, description)."""
GTOOLS = {
    "google.gmail_search": ("read", False, "Search your Gmail. args: {query, max?}"),
    "google.gmail_read": ("read", False, "Read one email. args: {id}"),
    "google.gmail_draft": ("write", False, "Create a Gmail draft. args: {to, subject, body}"),
    "google.gmail_send": ("send", True, "Send an email (approval). args: {to, subject, body}"),
    "google.sheets_create": ("write", False, "Create a spreadsheet. args: {title, rows?: [[...]]}"),
    "google.sheets_read": ("read", False, "Read a range. args: {spreadsheet_id, range?: 'Sheet1!A1:Z200'}"),
    "google.sheets_append": ("write", False, "Append rows. args: {spreadsheet_id, range: 'Sheet1', rows: [[...]]}"),
    "google.docs_create": ("write", False, "Create a Google Doc. args: {title, text}"),
    "google.docs_read": ("read", False, "Read a Google Doc. args: {document_id}"),
    "google.drive_search": ("read", False, "Search Drive files by name. args: {query}"),
    "google.drive_create_folder": ("write", False, "Create a Drive folder. args: {name}"),
    "google.calendar_list": ("read", False, "List upcoming events. args: {days?: 7}"),
    "google.calendar_create": ("write", True, "Create an event (approval). args: {summary, start: ISO, end: ISO, description?}"),
    "google.youtube_search": ("read", False, "Search YouTube videos. args: {query, max?}"),
    "google.classroom_courses": ("read", False, "List your active Google Classroom courses. args: {}"),
    "google.classroom_coursework": ("read", False, "List coursework for a course. args: {course_id}"),
}
