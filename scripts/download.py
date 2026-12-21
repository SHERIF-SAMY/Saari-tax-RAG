"""Download the tax law corpus. Usage: python scripts/download.py data/raw"""
import csv, hashlib, sys, time, urllib.request
from pathlib import Path

B = "https://eta.gov.eg/sites/default/files/"
G = {
 "1_facilitation": """2025-02/law_no.5.of_.2025.pdf 2025-02/law_no.6.of_.2025.pdf 2025-02/law_no.7.of_.2025.pdf
2026-08/law.no_.148.of_.2026.pdf 2026-08/law.no_.149.of_.2026.pdf 2026-08/law.no_.150.of_.2026.pdf 2026-08/law.no_.151.of_.2026.pdf
2026-08/law.no_.152.of_.2026.pdf 2026-08/law.no_.153.of_.2026.pdf 2026-08/law.no_.154.of_.2026.pdf
2026-08/law.no_.149.150.151.of_.2026.retractation.pdf 2026-08/mof.qarar_.no_.450.of_.2026.pdf
2025-12/mof.decision.no_.417.of_.2025.pdf 2025-12/mof.decision.no_.418.of_.2025.pdf 2025-12/mof.decision.no_.420.of_.2025.pdf
2025-05/qarar_no.167_of_2025.pdf 2025-03/decision.no_.90.of_.2025.pdf 2025-05/instructions.no_.17.of_.2025.pdf 2025-05/instructions.no_.25.of_.2025.pdf
2025-02/the_tax_incentives_and_facilitation_guide.v1.pdf 2025-03/nmwdhj_1_tysyrat_tlb_tswyt_nza_0.pdf
2025-03/nmwdhj_2_tysyrat_tlb_mhasbt_n_tsrf_qary_-arbah_rasmalyt_0.pdf""",
 "2_base_laws": """2024-03/law_no.91-2005.pdf 2024-03/law_no.991-2005.pdf 2024-03/vat-law_no.67-2016.pdf 2024-03/vat-law_no.66-2017.pdf
2024-03/law_no.206-2020.pdf 2024-03/law_no.286-2021.pdf 2024-03/law_no.79-2016.pdf 2026-05/law.no_.111.of_.1981.pdf
2026-05/law.no_.147.of_.1984.pdf 2025-03/law.no_.152.for_.2020.pdf 2025-03/qarar.no_.654.for_.2021.pdf""",
 "3_amendments": """2024-12/law_no._160_for_2024.pdf 2024-09/law_no.18-2024.pdf 2024-03/law_no.7-2024.pdf 2024-03/law_no.175-2023.pdf
2024-12/law_no._159_for_2023.pdf 2024-03/law_no.30-2023.pdf 2024-03/law_no.153-2022.pdf 2024-03/law_no.6-2022.pdf
2026-05/law_no.211-2020.pdf 2024-03/law_no.199-2020.pdf 2024-03/law_no.173-2020.pdf 2024-03/law_no.26-2020.pdf 2024-03/law_no.16-2020.pdf
2024-03/law_no.10-2019.pdf 2024-03/law_no.174-2018.pdf 2024-03/law_no.158-2018.pdf 2024-03/law_no.97-2018.pdf 2024-03/law_no.29-2018.pdf
2024-03/law_no.14-2018.pdf 2024-03/law_no.82-2017.pdf 2024-03/law_no.76-2017.pdf 2024-03/law_no.172-2015.pdf 2024-03/law_no.96-2015.pdf
2026-03/law.no_.17.of_.2015.pdf 2024-03/law_no.201-2014.pdf 2024-03/law_no.53-2014.pdf 2024-03/law_no.44-2014.pdf 2024-03/law_no.164-2013.pdf
2024-03/law_no.11-2013.pdf 2024-03/law_no.101-2012.pdf 2026-03/law.no_.778.of_.2010.pdf 2026-03/law.no_.196.of_.2008.pdf
2024-03/law_no.1-2007.pdf 2024-03/law_no.181-2005.pdf 2025-07/vat-law_no.157.of_.2025.pdf 2024-03/vat-law_no.177-2023.pdf
2024-03/vat-law_no.24-2023.pdf 2024-03/vat-law_no.3-2022.pdf 2024-03/vat-law_no.13-2020.pdf 2024-03/vat-law_no.329-2017.pdf
2024-03/vat-law_no.208-2017.pdf""",
 "9_excluded": """2026-03/law.no_.14.of_.2025.pdf""",
 "4_optional": """2024-10/law-72-2017.pdf 2024-10/qarar-2310-2017.pdf 2024-10/qarar-104-2022.pdf
2025-08/guide.of_.the_.egyptian.tax_.authority.services.second%20edition.pdf 2022-03/SMALL-PROJECTS_0.pdf 2022-03/rad-daryba-2021.pdf""",
}
# Not hosted by ETA: (category, file name, source page, download URL)
EXTRA = [("2_base_laws", "law_no.2-2018_health_insurance.pdf", "https://manshurat.org/node/22914",
          "https://manshurat.org/file/33130/download?token=eRDcwGHT")]

root = Path(sys.argv[1]); rows = []
jobs = [(cat, p.split("/")[-1].replace("%20", "_"), B + p, B + p) for cat, block in G.items() for p in block.split()] + EXTRA
for cat, name, source, url in jobs:
    d = root / cat; d.mkdir(parents=True, exist_ok=True); f = d / name
    try:
        if not f.exists():
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=90).read()
            if b"%PDF" not in data[:1024]: raise ValueError("not a PDF")
            f.write_bytes(data); time.sleep(0.4)
        data = f.read_bytes()
        rows.append([cat, name, source, len(data), hashlib.sha256(data).hexdigest(), "ok"])
    except Exception as e:
        rows.append([cat, name, source, 0, "", f"FAILED {e}"]); print("FAILED", source, e)
with open(root.parent / "sources.csv", "w", newline="", encoding="utf-8-sig") as h:
    w = csv.writer(h); w.writerow("category file url bytes sha256 status".split()); w.writerows(rows)
print(sum(r[5] == "ok" for r in rows), "ok of", len(rows), round(sum(r[3] for r in rows) / 1e6, 1), "MB")
