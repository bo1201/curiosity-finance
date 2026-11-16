# Shortcuts. `make all` = load the warehouse, check the data ties, build dbt, print the close report.
CLOSE_DATE ?= 2026-10-31

install:
	pip install -r requirements.txt

load:
	python load/load.py

verify:
	python answer_key/verify_ties.py

dbt:
	cd dbt && dbt build --profiles-dir . --vars '{close_date: "$(CLOSE_DATE)"}'

report:
	python ci/control_check_report.py

workbook:            ## formula-driven close workbook from the recon models -> ci/out/
	python ci/build_close_workbook.py --close $(CLOSE_DATE)

all: load verify dbt report workbook

regenerate:          ## rebuild every CSV from the generator (deterministic, ~2 min), then file it by source system
	python generate/generate_data.py && python generate/organize.py && python dbt/scripts/sync_from_sql.py

drive:
	python generate/build_drive_package.py
	python generate/build_close_folder.py --close $(CLOSE_DATE)

.PHONY: install load verify dbt report workbook all regenerate drive
