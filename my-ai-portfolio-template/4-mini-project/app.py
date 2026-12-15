import os
import json
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

try:
    from groq import Groq
except ImportError:
    Groq = None

# -------------------- App setup --------------------
BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

st.set_page_config(
    page_title="Project Timesheet Status Reporter",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Project Timesheet Status Reporter")
st.caption("Upload team timesheets, monitor project budgets, and prepare weekly status reports.")

REQUIRED_COLUMNS = [
    "entry_id", "employee", "project", "task",
    "date", "hours", "budget_hours"
]

def get_secret(name, default=None):
    """Read a setting from Streamlit Secrets first, then environment variables."""
    try:
        value = st.secrets.get(name, None)
        if value:
            return value
    except Exception:
        pass
    return os.getenv(name, default)

def read_prompt(filename):
    path = BASE_DIR / "prompts" / filename
    return path.read_text(encoding="utf-8") if path.exists() else ""

def calculate_status(total_hours, budget_hours):
    """RAG status is determined by Python rules, never by the LLM."""
    if budget_hours == 0:
        return "Review"
    percentage = (total_hours / budget_hours) * 100
    if percentage < 80:
        return "Green"
    if percentage <= 100:
        return "Amber"
    return "Red"

def validate_and_prepare(raw_df):
    if raw_df.empty:
        raise ValueError("The uploaded CSV is empty.")
    missing = [col for col in REQUIRED_COLUMNS if col not in raw_df.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))

    df = raw_df[REQUIRED_COLUMNS].copy()
    df["entry_id"] = df["entry_id"].astype("string").str.strip()
    df["employee"] = df["employee"].astype("string").str.strip()
    df["project"] = df["project"].astype("string").str.strip()
    df["task"] = df["task"].astype("string").str.strip()
    df["hours"] = pd.to_numeric(df["hours"], errors="coerce")
    df["budget_hours"] = pd.to_numeric(df["budget_hours"], errors="coerce")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    if df.isna().any().any():
        bad_columns = df.columns[df.isna().any()].tolist()
        raise ValueError("Missing or invalid values found in: " + ", ".join(bad_columns))
    if (df[["entry_id", "employee", "project", "task"]] == "").any().any():
        raise ValueError("ID, employee, project, and task fields cannot be blank.")
    if df["entry_id"].duplicated().any():
        raise ValueError("entry_id values must be unique.")
    if (df["hours"] < 0).any():
        raise ValueError("Logged hours cannot be negative.")
    if (df["budget_hours"] < 0).any():
        raise ValueError("Budget hours cannot be negative.")

    # A project's budget must be consistent across its rows.
    budgets_per_project = df.groupby("project")["budget_hours"].nunique()
    inconsistent = budgets_per_project[budgets_per_project > 1].index.tolist()
    if inconsistent:
        raise ValueError(
            "Inconsistent budget_hours for project(s): " + ", ".join(inconsistent)
        )
    return df

def build_project_summary(df):
    summary = (
        df.groupby("project", as_index=False)
        .agg(
            total_hours=("hours", "sum"),
            budget_hours=("budget_hours", "first"),
            entry_count=("entry_id", "count")
        )
    )
    summary["budget_used_pct"] = summary.apply(
        lambda r: (r["total_hours"] / r["budget_hours"] * 100)
        if r["budget_hours"] > 0 else None,
        axis=1
    )
    summary["status"] = summary.apply(
        lambda r: calculate_status(r["total_hours"], r["budget_hours"]),
        axis=1
    )
    return summary

def call_groq(prompt):
    api_key = get_secret("GROQ_API_KEY")
    model = get_secret("GROQ_MODEL")
    if not api_key:
        raise RuntimeError("Groq API key is not configured. Add GROQ_API_KEY to .env or Streamlit Secrets.")
    if not model:
        raise RuntimeError("Groq model is not configured. Add GROQ_MODEL to .env or Streamlit Secrets.")
    if Groq is None:
        raise RuntimeError("Groq package is missing. Run: pip install groq")
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2
    )
    content = response.choices[0].message.content
    if not content or not content.strip():
        raise RuntimeError("The AI returned an empty response.")
    return content.strip()

def clean_json_response(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return json.loads(text)

def safe_filename(name):
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(name))

# -------------------- Sidebar --------------------
with st.sidebar:
    st.header("About this project")
    st.write("This app uses Pandas for calculations and Groq AI for written explanations.")
    st.info("RAG status is calculated by Python: Green < 80%, Amber 80–100%, Red > 100%.")
    st.write("A zero-hour budget is marked **Review** because percentage usage cannot be calculated.")

# -------------------- Upload --------------------
uploaded_file = st.file_uploader("Upload timesheets.csv", type=["csv"])

if uploaded_file is None:
    st.info("Upload a CSV file to begin. A sample file is available in the project's data folder.")
    st.stop()

try:
    raw_df = pd.read_csv(uploaded_file)
    df = validate_and_prepare(raw_df)
except Exception as exc:
    st.error(f"Could not process the CSV: {exc}")
    st.stop()

if len(df) < 200:
    st.warning(f"The assignment requires at least 200 rows. This file contains {len(df)} rows.")

st.subheader("1. Uploaded timesheet preview")
st.dataframe(df.head(30), use_container_width=True)
st.caption(f"Loaded {len(df)} timesheet entries.")

# -------------------- Calculations --------------------
summary = build_project_summary(df)

daily_hours = (
    df.groupby(["employee", "date"], as_index=False)
    .agg(daily_hours=("hours", "sum"))
)
flagged_days = daily_hours[daily_hours["daily_hours"] > 12].copy()

st.subheader("2. Key metrics")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Timesheet entries", f"{len(df):,}")
m2.metric("Projects", f"{df['project'].nunique():,}")
m3.metric("Total hours", f"{df['hours'].sum():,.1f}")
m4.metric("Days over 12 hours", f"{len(flagged_days):,}")

st.subheader("3. Project budget summary")
display_summary = summary.copy()
display_summary["budget_used_pct"] = display_summary["budget_used_pct"].map(
    lambda x: "Not calculable" if pd.isna(x) else f"{x:.2f}%"
)
st.dataframe(display_summary, use_container_width=True)

st.subheader("4. Project effort chart")
chart_data = summary.set_index("project")[["total_hours"]]
st.bar_chart(chart_data)

st.subheader("5. Daily entries flagged for review")
if flagged_days.empty:
    st.success("No employee-day totals exceed 12 hours.")
else:
    st.warning("These employee-day totals exceed 12 hours. Review them; do not automatically delete them.")
    st.dataframe(flagged_days, use_container_width=True)

st.download_button(
    "Download project budget summary (CSV)",
    data=summary.to_csv(index=False).encode("utf-8"),
    file_name="project_budget_summary.csv",
    mime="text/csv"
)

# -------------------- AI reports --------------------
st.subheader("6. AI project summaries and weekly status emails")
st.caption("AI receives only project-specific task descriptions and calculated project figures—not the complete CSV.")

if st.button("Generate AI status reports", type="primary"):
    for _, row in summary.iterrows():
        project = row["project"]
        st.markdown(f"### {project}")

        # Limit and deduplicate task descriptions sent to the model.
        tasks = (
            df.loc[df["project"] == project, "task"]
            .drop_duplicates()
            .head(40)
            .tolist()
        )
        task_text = json.dumps(tasks, ensure_ascii=False)

        if row["budget_hours"] == 0:
            st.warning("Budget is zero. Status is Review; percentage usage cannot be calculated. Please check the project budget.")
            continue

        pct = float(row["budget_used_pct"])
        computed_status = row["status"]

        try:
            summary_prompt = f"""
{read_prompt("project_summary.txt")}

Project: {project}
Task descriptions (maximum 40): {task_text}
"""
            project_work_summary = call_groq(summary_prompt)

            reason_prompt = f"""
{read_prompt("status_reason.txt")}

Project: {project}
Total hours: {row['total_hours']:.2f}
Budget hours: {row['budget_hours']:.2f}
Budget used: {pct:.2f}%
Python-computed status: {computed_status}

Return JSON with exactly these keys: status, reason.
The status value must be exactly the supplied Python-computed status.
"""
            ai_status_response = call_groq(reason_prompt)
            ai_status_data = clean_json_response(ai_status_response)

            # Reject AI output if it contradicts the Python status or is malformed.
            if ai_status_data.get("status") != computed_status:
                reason = "AI explanation rejected because its status did not match the Python-computed status."
                st.warning(reason)
            elif not isinstance(ai_status_data.get("reason"), str) or not ai_status_data["reason"].strip():
                reason = "AI explanation was empty or invalid; use the calculated figures for review."
                st.warning(reason)
            else:
                reason = ai_status_data["reason"].strip()

            email_prompt = f"""
{read_prompt("weekly_email.txt")}

Project: {project}
Work summary: {project_work_summary}
Total hours: {row['total_hours']:.2f}
Budget hours: {row['budget_hours']:.2f}
Budget used: {pct:.2f}%
Python-computed status: {computed_status}
Status explanation: {reason}
"""
            email_text = call_groq(email_prompt)

            st.markdown("**Work completed summary**")
            st.write(project_work_summary)
            st.markdown(f"**Python-computed RAG status: {computed_status}**")
            st.write(reason)
            st.markdown("**Weekly status email preview**")
            st.text_area(
                f"Email preview — {project}",
                value=email_text,
                height=220,
                key=f"email_{safe_filename(project)}"
            )
            st.download_button(
                "Download this project's email",
                data=email_text,
                file_name=f"{safe_filename(project)}_weekly_status.txt",
                mime="text/plain",
                key=f"download_{safe_filename(project)}"
            )

        except Exception as exc:
            st.error(f"Could not generate the AI report for {project}. Check your API settings and try again. Details: {exc}")

st.divider()
st.caption("Responsible AI: this tool does not rank employees. Unusual entries are flagged for human review.")
