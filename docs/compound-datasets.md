# Compound datasets

## Downloaded libraries

`Libraries > Download Compound Libraries...` lists the libraries published on Hugging Face (`LIBRARIES` in `gui/compound_libraries.py`), shows the license of each before it is downloaded, and switches installed ones on and off. They are kept in the `libraries` folder of the user's configuration folder, apart from `compounds.xml`, and their groups appear in Compounds Search.

Each library is a dataset with one or more files ending with `_processed.xml`, in the mMass format. What the window shows about it comes from:

- `metadata.json`, if there is one: `id`, `title`, `description`, `version`, `license`, `license_url`, `attribution`, `source`, `changes`, number of `compounds`, `groups` with their sizes, and `files` with the size in `bytes` and the `sha256` of each
- otherwise what `compound-libraries-builder` writes: `README.md`, `validation_report.json`, and the sizes and checksums Hugging Face lists. A license that `README.md` does not state is taken from `LICENSES` in `gui/compound_libraries.py`
- `LICENSE`, if there is one: the full text, shown before the download. Otherwise the window links to the license

A group called `ProcessedGroup` is shown under the name of its library and file, such as `HMDB detected`. Libraries in the list that are not published yet are left out of the window.

Tags of the dataset are offered as older versions. To try libraries that are not published yet, set `MMASSX_LIBRARIES_SERVER` to a server with the same paths.

## HMDB and KEGG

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
