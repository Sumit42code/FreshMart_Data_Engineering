# Sumit, yahin se start karo

Code package complete hai. Pehla run apne laptop par karna hai; abhi koi practice question nahi hai.

1. ZIP extract karo. `FreshMart_Graduate_Data_Engineering_Complete` folder kholo.
2. Isi folder mein PowerShell kholo. Yahin `run_pipeline.py` dikhni chahiye.
3. Sirf ye command chalao:

```powershell
py run_pipeline.py demo --date 2026-12-16
```

Is first command ke liye Python ke alawa pip, Docker, database password ya Azure account nahi chahiye.
Python 3.13.7 ke saath code compatible hai; implementation verification Python 3.12 par hui hai.

Command khud ye sab karegi:

| Kaam | Expected result |
|---|---|
| Tumhara original cleaned FreshMart data load | 12,000 sales; revenue NZD 402,858.70; profit NZD 97,510.61 |
| Naye daily sales CSV se load | 60 new sales |
| Same CSV dobara run | 0 new sales; 60 unchanged |
| Ek price missing ho | 59 load; 1 quarantine |
| Verified source se correction | Missing sale load; raw file unchanged |
| Existing transaction correct | 1 update; duplicate sale nahi |
| Local HTTP API ke 3 JSON pages | 60 sales extract aur load |
| Source column rename ho | FAILED; committed sales safe |
| Reviewed column alias use ho | Batch successfully load |

Demo ke beech `Schema change blocked: FAILED` **expected** hai. Last check `final_sales_count: 12240` aur `fresh: true` aana chahiye. Complete command ka exit code 0 hona chahiye.

Phir ye files kholo:

- `workspace/reports/morning_report.md` — readable result.
- `workspace/reports/demo_result.json` — demo ke saare checks.
- `workspace/reports/rejects.csv` — kis record mein kya problem thi.
- `workspace/exports/daily_sales.csv` — Power BI ke liye daily output.

`workspace/warehouse.sqlite` actual local database hai. Raw files `workspace/raw/` mein preserve hain.

**Bas pehla run itna hi hai.** Default demo date fixed rakhi hai taaki Windows timezone setup ke bina bhi same result aaye.

Daily automatic GitHub run activate karne ke exact steps `docs/GITHUB_SETUP.md` mein hain. PostgreSQL + dbt ke steps `docs/POSTGRES_DBT.md` mein hain. In dono guides ko first command ke saath mix karne ki zaroorat nahi.

Ye synthetic portfolio pipeline hai. Is GitHub repository mein daily workflow configured hai; Actions tab par actual run results dekho. Hosted PostgreSQL, Azure aur existing Power BI publication alag optional setup hain; unhe provision nahi kiya gaya hai.
