# Reconstruct the evidence

The release archive contains public aggregate counts. There are no claimant records. Rebuild into a new directory, compare against the pinned files and inspect changes before replacing any history.

## Federal releases

[The weekly release archive](https://oui.doleta.gov/unemploy/claims_arch.asp) publishes initial claims. The [December 23 release](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261898.pdf) illustrates the definitions on pages 5, 7 and 9. Use the embargo line in Eastern time, the reference Saturday and the advance and prior initial-claims columns in the unadjusted state table. The later prior column is the residence target. A new report is never assigned to a nonadjacent week.

The [index](../worldbranch/data/releases.csv) covers 149 releases from January 4, 2024 through December 23, 2026. The [counts](../worldbranch/data/claims.csv) have 53 rows per release, including Puerto Rico and the Virgin Islands for reconciliation only. Each report passes all 53 change identities, both US totals and a match of its prior column to the separate detailed table. A table hash covers the 53 canonical CSV data lines including their final line feeds, not the PDF bytes. Asterisks are transcribed as counts. Meanings vary by report. The [November 20, 2025 notice](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20251509.pdf) documents the missed October 2 through November 13 reports.

The first extraction used the text view of each dated federal PDF. A second pass checked all 149 original PDF files, covering 1,345 pages and 7,897 table rows. The normalized dates, counts and markers matched after the split-label correction documented below. The reconstruction program also accepts page-layout text or local PDFs. For the two exceptional locations see [May 28](https://oui.doleta.gov/press/2026/052826.pdf) and [September 10](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/20261503.pdf). The parser refuses inconsistent tables. Compare failed PDFs manually with the print pages instead of accepting a different vintage.

```sh
python3 -m pip install 'pypdf==6.21.4' 'openpyxl==3.1.5'
python3 -m research.claims cache/dol rebuilt --manifest worldbranch/data/releases.csv
cmp rebuilt/claims.csv worldbranch/data/claims.csv
cmp rebuilt/releases.csv worldbranch/data/releases.csv
python3 -m research.flows cache/acs rebuilt/flows.csv
cmp rebuilt/flows.csv worldbranch/data/flows.csv
```

For an off-network reconstruction, stage PDFs as the document IDs plus `.pdf` in the cache. With `--text` use `.txt` and preserve table rows. If extraction order varies, inspect stars and the prior-week table. The release digest and the reconciliation checks are independent of PDF text wrapping.

To extend the tape, preserve the original evidence directory. Put the new dated report beside the cached PDFs and rebuild all files into another empty folder without `--manifest`. Carry over the unchanged states and flows files. Run `python3 -m worldbranch resolve results/open-2026-12-23.jsonl --data rebuilt` to check original identities and score only an exact, already published next report. Do not replace the locked cohort.

## Verify the original PDF files

The [file index](../results/report-files.csv) pairs a digest of each original PDF with the digest of its normalized rows. Use the report number as the filename, including for URLs whose published filename differs. The commands read local files without network access. Supply one or more document numbers for a partial check, or omit them to check the complete directory.

```sh
python3 -m research.sources cache/dol
python3 -m research.sources cache/dol 20241951 20261132 20261188 --extract
python3 -m research.sources cache/dol --extract
```

The first command checks file sizes and SHA-256. The extraction option also checks page counts, publication dates, reference weeks and all normalized rows. Parsing uses pypdf 6.21.4. A different PDF hash may mean a repackaged file or a revision. Preserve both copies and inspect the tables before adopting a change. Matching a digest does not establish the publication time on its own.

The original [September 19, 2024 PDF](https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20241951.pdf) inserts extra horizontal space in the District of Columbia label during layout extraction. Version 0.1.1 matches split words only when the letters form a complete known jurisdiction. It keeps numeric fields and estimate markers intact. The stored table already agreed with the two published counts, 488 and 481. No forecast was reissued.

## Add one release

Keep the original file intact. The new tape consists of the original release prefix plus one exact successor. For a full rehearsal with the two July reports, run these commands in the checkout.

```sh
python3 -m worldbranch issue 2026-07-02 WA -o july-original.json
python3 -m worldbranch advance july-original.json 20261188 july-archive
python3 -m worldbranch report 2026-07-02 WA --data july-archive --reveal
python3 -m worldbranch export july.html --data july-archive --case 2026-07-02 WA --case 2026-07-09 WA
python3 -m worldbranch serve --data july-archive
```

An eight-digit number selects an already archived report. To add an actual new publication, obtain the dated Department of Labor PDF or a faithful text extraction. Verify the document number and source, then name the file with its eight-digit document number followed by `.pdf` or `.txt`. The PDF path needs the optional `pypdf` package. A local file passes structural and accounting checks. These cannot authenticate its origin. The link in the receipt is inferred from the document number.

For the outstanding cohort, once the report for the week ending December 26, 2026 is public, assign its path to `REPORT`. The repository contains no such outcome.

```sh
python3 -m worldbranch advance results/open-2026-12-23.jsonl "$REPORT" next-archive
python3 -m worldbranch resolve results/open-2026-12-23.jsonl --data next-archive
python3 -m worldbranch serve --data next-archive
```

The command first reconstructs the original from its prefix. A single exported snapshot is treated as a historical reconstruction. A prospective run needs all 51 chained originals, registration before the outcome, and an adjacent reference week. It scores the frozen distributions before updating the in-memory history. The receipt is written first, followed by the two CSV files and a final readiness record. A reader rejects a partial update or a changed file. A repeat checks completed bytes, adds only missing files and refuses any conflict. If the report is missing, out of order or late relative to a gap, the preceding original stays open. Run `python3 -m tests.update check-advance` to exercise interruption, conflict and retry.

Use `--data` on subsequent commands to select the new release directory. The SDK keeps the shipped geographic tables. The studio opens at the latest release of an updated directory and labels the Experiments page as a separate, fixed historical study. A custom casebook with no `--case` defaults to Washington on the latest available date. The command leaves the installed data, old receipts and original forecasts unchanged.

## Commuting

Use [2011–15](https://www.census.gov/data/tables/2015/demo/metro-micro/commuting-flows-2015.html) and [2016–20](https://www.census.gov/data/tables/2020/demo/metro-micro/commuting-flows-2020.html) ACS commuting flows, workers aged 16 or older. These are five-year estimates. Neither a work location nor a commuting route identifies a claim. The workbook metadata for the newer table dates to June 30, 2023. Both tabulations predate the study. No exact first-upload instant is inferred. The pipeline sums county cells by workplace and residence inside the 51-office population, excluding all outside destinations. Workers total 143,522,595 and 153,579,419 respectively. Both geographic sorts of the newer table must agree. The reconstruction checks three SHA-256 digests before reading. Pass `--mirror` to use the [archived public workbooks](https://github.com/LukeJamesMiller/SubstanceNet/tree/3161cad39e7e9b9e1ace96d50b6f2eb5414ba65b/snapshots/first-2025-12/row_55) used in this build. The mirror date is not a historical availability claim.

The [survey sensitivity checks](network-limits.md) also use the margin-of-error column of each original workbook. They apply simultaneous changes to a separate copy of the network. The original forecasts retain their exact input matrix and digests.

## Accounting

The [2022 BLS mean wage](https://www.bls.gov/oes/2022/may/oes434061.htm) for eligibility interviewers is $24.05 per hour. Assume 20 minutes per record and round the resulting slot price to $8.02. Rush cost is $12.03, a 1.5 multiplier used for this exercise. The [DOL overtime overview](https://www.dol.gov/agencies/whd/overtime) motivates the multiplier. No legal pay obligation is inferred. The imagined office buys follow-up capacity after the filings occurred. Salary already committed to regular capacity is common to both actions. Costs and counterfactual savings are never observed payroll.

## Distribution

Only aggregate numerical facts from US federal data are included. No private database, credentials, PDFs, survey microdata, model weights or external source checkouts are distributed. IBM Plex Sans and Mono Latin 1 are from [IBM Plex](https://github.com/IBM/plex/tree/8b06138d4db20ddf4436d25717e9e6fe0be7ed7f) under the [SIL Open Font License](../worldbranch/static/type/LICENSE.txt).
