# the URL for the source data
data_url = https://www.polizei-berlin.eu/Fahrraddiebstahl/Fahrraddiebstahl.csv
# additional RDF graphs we want to download
blnal_url = https://raw.githubusercontent.com/berlin/lod-vocabulary/main/data/blnal/blnal.ttl
crimevoc_url = https://raw.githubusercontent.com/berlin/lod-vocabulary/main/data/crimevoc/crimevoc.ttl
lorvoc_url = https://raw.githubusercontent.com/berlin/lod-vocabulary/main/data/lorunits/units.ttl
lor_url = https://raw.githubusercontent.com/berlinonline/lod-berlin-lor/main/data/target/lors.ttl

BT_BASE = https://berlin.github.io/lod-bicycle_theft
YEARS := 2020 2021 2022 2023 2024 2025 2026

build_rdf: data/temp/all.nt

generate:
	python bin/generate.py

generate+serve_locally:
	python bin/generate.py --site_url http://localhost:8000 --serve

# download certain vocabularies, so that we have labels for classes and properties
data/temp/blnal.ttl: data/temp
	@echo "download $(blnal_url) ..."
	@echo "writing to $@ ..."
	@curl -s -o $@ "$(blnal_url)"

data/temp/crimevoc.ttl: data/temp
	@echo "download $(crimevoc_url) ..."
	@echo "writing to $@ ..."
	@curl -s -o $@ "$(crimevoc_url)"

data/temp/lorvoc.ttl: data/temp
	@echo "download $(lorvoc_url) ..."
	@echo "writing to $@ ..."
	@curl -s -o $@ "$(lorvoc_url)"

data/temp/lors.ttl: data/temp
	@echo "download $(lor_url) ..."
	@echo "writing to $@ ..."
	@curl -s -o $@ "$(lor_url)"

# These are historical data from files that have been assembled from various places
data/temp/historical.csv: data/historical data/temp
	{ \
		head -n 1 "$$(find $< -maxdepth 1 -name '*.csv' -print -quit)"; \
		csvstack $</*.csv | \
		tail -n +2 | \
		sort -t',' -k2.7,2.10 -k2.4,2.5 -k2.1,2.2 -k3 ;\
	} | uniq > $@

# These are the current data
data/temp/fahrraddiebstahl.csv: data/temp
	@echo "download $(data_url) and convert from ISO-8859-1 to UTF-8 ..."
	@echo "writing to $@ ..."
	@curl -s "$(data_url)" | iconv -f ISO-8859-1 -t UTF-8 > $@

# combine historical and current, sort by year, month, date within the second column
# (which has format "dd.mm.yyyy"), then time in third column
data/temp/all_done.csv: data/temp/historical.csv data/temp/fahrraddiebstahl.csv
	{ \
		head -n 1 $< ; \
		csvstack $^ | \
		tail -n +2 | \
		sort -t',' -k2.7,2.10 -k2.4,2.5 -k2.1,2.2 -k3 ;\
	} | uniq > $@

csv_years: data/temp/all_done.csv data/temp
	$(eval INPUT := $<)
	$(eval OUTDIR := $(word 2,$^))

	$(foreach YEAR,$(YEARS), \
		csvgrep -c TATZEIT_ANFANG_DATUM -r $(YEAR) $(INPUT) > \
		$(OUTDIR)/year_$(YEAR).csv; \
	)

ntriple_years: data/temp csv_years
	$(eval DIR := $<)
	$(foreach YEAR,$(YEARS), \
		python bin/create_csvw_metadata.py $(DIR)/year_$(YEAR).csv > \
		$(DIR)/year_$(YEAR).csv-metadata.json; \
		bundle exec rdf serialize \
		--input-format tabular \
		--output-format ntriples \
		--minimal \
		$(DIR)/year_$(YEAR).csv > $(DIR)/year_$(YEAR).ntriples; \
	)

data/temp/%_partial.csv: data/temp/%_done.csv
	@echo "generate a short subset of $< ..."
	@echo "writing to $@ ..."
	@head -200 $< > $@

data/temp/%.ttl: data/temp/%.csv
	@echo "converting $< to RDF (turtle) ..."
	@echo "writing to $@ ..."
	@python bin/csv2rdf.py $< > $@

data/final/observation_sets-observations.ttl: 
	sparql --data data/temp/all_done.ttl --query query/all_observations.rq --results=ntriples > $@

# This target creates the RDF file that serves as the input to the static site generator.
# All data should be merged in this file. This should include at least the VOID dataset
# description and the actual data.
# If you want to have access to vocabulary labels etc., you also need to include those 
# vocablaries here.
# The target works by merging all prerequisites 
data/temp/all.nt: data/temp void.ttl data/temp/blnal.ttl data/temp/crimevoc.ttl data/temp/lorvoc.ttl data/temp/lors.ttl data/temp/all_done.ttl data/vocab/bike_theft_voc.ttl data/static/observation_sets.ttl
	@echo "combining $(filter-out $<,$^) to $@ ..."
	@rdfpipe -o ntriples $(filter-out $<,$^) > $@

data/test/all.nt: data/temp void.ttl data/temp/blnal.ttl data/temp/crimevoc.ttl data/temp/lorvoc.ttl data/temp/lors.ttl data/temp/all_partial.ttl data/vocab/bike_theft_voc.ttl data/static/observation_sets.ttl
	@echo "combining $(filter-out $<,$^) to $@ ..."
	@rdfpipe -o ntriples $(filter-out $<,$^) > $@

.PHONY: data/target/all.ttl
data/target/all.ttl: data/temp/all_done.ttl data/static/observation_sets.ttl void.ttl
	@echo "combining $^ to $@ ..."
	@rdfpipe -o turtle $^ > $@

# Housekeeping

clean: clean-temp

clean-temp:
	@echo "deleting temp folder ..."
	@rm -rf data/temp

data/temp:
	@echo "creating temp directory ..."
	@mkdir -p data/temp

