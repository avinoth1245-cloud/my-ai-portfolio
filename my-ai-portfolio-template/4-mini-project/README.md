# Project Timesheet Status Reporter

## Overview
A Streamlit application that analyzes project timesheets, calculates project effort and budget utilization with Pandas, flags employee-day totals above 12 hours, and uses the Groq API to draft project summaries and weekly status emails.

## Dataset
`data/timesheets.csv` is synthetic sample data containing 200 rows. Columns:
`entry_id`, `employee`, `project`, `task`, `date`, `hours`, `budget_hours`.

## Technology stack
- Python
- Streamlit
- Pandas
- Groq API
- python-dotenv

## RAG rules
- Green: budget used below 80%
- Amber: budget used from 80% through 100%
- Red: budget used above 100%
- Review: zero budget; percentage cannot be calculated

Python calculates the status. AI only explains it. AI responses that contradict the Python status are rejected.

## Run locally
1. Install Python.
2. Open this folder in VS Code.
3. Create and activate a virtual environment.
4. Install dependencies: `pip install -r requirements.txt`
5. Copy `.env.example` to `.env` and add your Groq API key and a currently available model name.
6. Run: `streamlit run app.py`

Never commit `.env` or real personal/confidential data.

## AI workflow
The app sends project-specific task descriptions and calculated project figures to Groq. It does not send the entire CSV. Prompt templates are stored in `prompts/`.

## Testing
Record at least 10 actual test runs in `test-log.md`. Include empty/invalid files, missing columns, each RAG boundary, zero budget, a 24-hour day, and API failure. Do not mark tests as passed until you run them.

## Responsible AI
- Do not rank or judge individual employees.
- Flag unusual employee-day totals for human review; do not delete them.
- Use synthetic or properly anonymized data.
- Keep API credentials out of source control.

## Deployment
Deploy `app.py` from GitHub using Streamlit Community Cloud. Add `GROQ_API_KEY` and `GROQ_MODEL` in the app's Secrets settings. Add the live URL here after deployment.
