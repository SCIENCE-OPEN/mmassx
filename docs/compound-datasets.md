# Compound datasets

How the HMDB and KEGG compounds were downloaded and converted for the compound library, with the scripts in `datasets/`. The HMDB v5 groups in `configs/compounds.xml` were made this way.


- **HMDB database** was processed by these steps:

  - downloaded `All Metabolites` manually from the https://hmdb.ca/downloads and unzipped into `$ cd datasets/HMDB` & `$ unzip hmdb_metabolites.zip`
  - downloaded `.xml` were split into multiple `.xml` files using
  ```
  $ mkdir -p hmdb_metabolites_split_output
  $ cd hmdb_metabolites_split_output
  $ # sudo apt install xml-twig-tools
  $ xml_split < ../hmdb_metabolites.xml
  ```
  - converted split `.xml` to one `.csv` using `$ cd datasets/HMDB` & `$ python split_xml_to_one_csv.py hmdb_metabolites_split_output hmdb_metabolites.csv`
  - sanitized and split one `.csv` into `.xml|.csv` by status column (`detected`, `quantified`, ..) using `$ cd datasets` & `$ python3 sanitize_csv_and_create_split_up_csv_and_xml.py HMDB/hmdb_metabolites.csv` with output:
  ```
  Final XML saved: hmdb_metabolites_quantified_processed.xml
  Fixed CSV saved: hmdb_metabolites_quantified_processed.csv
  Final XML saved: hmdb_metabolites_detected_processed.xml
  Fixed CSV saved: hmdb_metabolites_detected_processed.csv
  Final XML saved: hmdb_metabolites_expected_processed.xml
  Fixed CSV saved: hmdb_metabolites_expected_processed.csv
  Final XML saved: hmdb_metabolites_predicted_processed.xml
  Fixed CSV saved: hmdb_metabolites_predicted_processed.csv
  Processing complete
  ```

- **KEGG database** was processed by these steps:

  - downloaded `All Metabolites` from API using `$ cd datasets/KEGG` and `$ python3 download.py` with output:
  ```
  Found 19464 missing compounds. Downloading in batches...
  ...
  Download complete in 924.56 seconds.
  ```
  - sanitized output `.csv` into `.xml|.csv` using `$ cd datasets` & `$ python3 sanitize_csv_and_create_split_up_csv_and_xml.py KEGG/kegg_metabolites.csv` with output:
  ```
  Final XML saved: kegg_metabolites_processed.xml
  Fixed CSV saved: kegg_metabolites_processed.csv
  Processing complete.
  ```
