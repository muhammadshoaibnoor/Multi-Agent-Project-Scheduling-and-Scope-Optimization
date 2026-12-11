# Multi-Agent Project Scheduling and Scope Optimization

**Course:** CSC-360 (Namal University)  
**Track:** B — Software-based AI System  
**Team:** Muhammad Shoaib and Tayyab Shahzad

## Overview

Small software and digital marketing teams work with limited developers, task dependencies, and fixed deadlines. When a client asks for a new feature mid-project, this system models the problem as a Resource Constrained Project Scheduling Problem (RCPSP) in **days** and runs a four-agent pipeline:

1. **Request Analysis Agent** — Extracts candidate tasks, durations, developer demands, and dependencies from natural-language client requests using Google Gemini (`google-genai`) with an automatic rule-based fallback, followed by human review.
2. **Project Planning Agent** — Builds the dependency graph, generates schedules via a shared Serial Schedule Generation Scheme (SGS) using Greedy baseline, a custom Genetic Algorithm (GA), and Google OR-Tools CP-SAT, and compares full rescheduling against schedule repair.
3. **Evaluation and Risk Agent** — Computes makespan, missed deadlines, overtime cost, developer utilization, moved tasks, and 200-run Monte Carlo schedule robustness under duration uncertainty.
4. **Recommendation Agent** — Summarizes schedule and cost impact, drafts a plain-text change order with suggested price and new deadline, and records owner approval in MySQL.

## Overtime Cost Definition

Overtime cost is defined as the total **developer-days of work scheduled on or after the project deadline** multiplied by the project overtime rate:

$$\text{Overtime Cost} = \left(\sum_{i} \text{days\_after\_deadline}(i) \times \text{developers}(i)\right) \times \text{overtime\_rate}$$

All durations, start times, finish times, and deadlines use **days** as the single time unit.

## PSPLIB Benchmark Usage and Download Instructions

This repository includes an offline sample PSPLIB `.sm` file and a CSV of best-known makespans in `data/` so benchmark evaluation works offline out of the box.

**Important scope note:** Standard PSPLIB instances (`j30`, `j60`) do not define task/project deadlines or monetary rates. Therefore, PSPLIB instances are used strictly to evaluate **makespan optimality gap** (% gap to best-known makespan) and **runtime scalability**, whereas deadline violations, overtime cost, and change-order pricing are evaluated on software project scenarios.

To run larger PSPLIB benchmark sets locally:
1. Visit the official PSPLIB archive: https://www.om-db.wi.tum.de/psplib/
2. Download `j30.sm.tgz` or `j60.sm.tgz` from the single-mode RCPSP dataset page, together with the optimal/best-known solutions table (`j30opt.sm` / `j60hrs.sm`).
3. Extract `.sm` files into `data/psplib/` and load any `.sm` file through the PSPLIB loader or the Streamlit interface.

## Prerequisites and Environment Variables

- Python 3.10+
- MySQL 9.6 running locally with an existing database named `project_scheduling`

Configure the following environment variables in Windows before running the application (never hardcode credentials in source files):

- `MYSQL_HOST` (default: `localhost`)
- `MYSQL_PORT` (default: `3306`)
- `MYSQL_USER` (default: `root`)
- `MYSQL_PASSWORD`
- `MYSQL_DATABASE` (default: `project_scheduling`)
- `GEMINI_API_KEY` (optional; if unset or unavailable, the rule-based parser runs automatically)

## Installation

```powershell
python -m pip install -r requirements.txt
```

## Running the System

Run configuration and database connectivity check:

```powershell
python main.py
```

Launch the Streamlit interface (once UI modules are installed):

```powershell
streamlit run src/app.py
```

Run automated tests:

```powershell
pytest
```

## Credits and Open-Source Libraries

- **Python 3.10+** — Core implementation language and standard library (`dataclasses`, `json`, `random`, `os`).
- **NumPy** (Harris et al.) — Numerical arrays and Monte Carlo duration sampling.
- **Pandas** (McKinney et al.) — Tabular schedule, metric, and experiment summaries.
- **Matplotlib** (Hunter) — Gantt charts, convergence curves, and experimental plots.
- **Google OR-Tools CP-SAT** (Perron & Furnon, Google) — Reference constraint-programming RCPSP solver using interval variables and cumulative resource constraints.
- **Streamlit** — Interactive browser-based multi-tab project management interface.
- **Pytest** — Automated unit and integration testing framework.
- **MySQL Server & mysql-connector-python** (Oracle) — Relational persistence for projects, tasks, schedules, and change orders.
- **Google GenAI SDK (`google-genai`)** — Gemini model client for structured natural-language request extraction.
- **PSPLIB** (Kolisch & Sprecher, Technical University of Munich) — Standard RCPSP benchmark instance format and reference makespans.
