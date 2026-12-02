# GEO Datasets Recommendation System: An Integrated Database Approach

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![R 4.2.2](https://img.shields.io/badge/R-4.2.2-276DC3.svg)](https://cran.r-project.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Database: SQLite3](https://img.shields.io/badge/Database-SQLite3-lightgrey.svg)](https://www.sqlite.org/)

---

## Table of Contents
- [Overview](#overview)
- [Prerequisites & Environment Requirements](#prerequisites--environment-requirements)
- [Workflow & Execution](#workflow--execution)
- [Author & Contact](#author--contact)

---

## Overview

Finding relevant genomic datasets within public repositories like NCBI GEO often requires manual, keyword-based queries that overlook latent semantic relationships between studies. This framework formulates dataset retrieval as a recommendation problem:

- **Entity Integration:** Disambiguates author entities across GEO and PubMed records using contact email mapping, affiliation parsing, and SVM classifiers.
- **Multi-Field Content Filtering:** Calculates item-item similarity vectors using text metadata combinations (Title, Summary, Overall Design, Experiment Type, and Organism).
- **Metric Aggregation:** Evaluates Min, Max, and Average pooling aggregation functions over 3-field and 5-field configurations to score candidate datasets against historical author profiles.

---

## Prerequisites & Environment Requirements

Before running the pipeline, ensure your environment meets the following software version requirements:

- **Python:** `>= 3.8` 
- **R:** `4.2.2` 

Then install required dependencies:
```
pip install -r requirements.txt
```
```
Rscript ./src/install.R
```


## Workflow & Execution

Follow these four sequential steps to build the database, populate all tables, compute GEO dataset similarity scores, and export the evaluation figures.




### Step 1: Initialize the Empty Database

Run `database_construction.py` to create the SQLite database (`./test/sample.db`) and initialize its relational schema across eight tables (`series`, `publication`, `author`, `affiliation`, `publication_series`, `author_affiliation`, `author_publication`, and `author_series`):

```
python ./src/database_construction.py
```

### Step 2: Populate the Database

Run `import_table.py` to import the corresponding table CSV files from `./data/` into `./test/sample.db`:

```
python ./src/import_table.py
```

### Step 3: Compute GEO Dataset Similarity Scores

Run `compute_similarity.py` to retrieve the GEO series metadata from `./test/sample.db` and the historical and testing data from `./data/train_test/`, and compute the similarity scores between each test GEO dataset and every historical GEO dataset, using the minimum, maximum, or average aggregation functions:
 
```
python ./src/compute_similarity.py
```

### Step 4: Produce Performance Diagrams

Run `performance_curve.R` to evaluate Precision, Recall, and F1 scores across similarity thresholds (`0.00` to `1.00` in steps of `0.05`) and generate the performance diagrams (`5f_performance_vectorVersion.pdf` and `3f_performance_vectorVersion.pdf`) in `./test/evaluation/`:

```
Rscript ./src/performance_curve.R
```


## Author & Contact
- **Yu Bin (Gary) Chen**  
  - The University of Texas Health Science Center at Houston (UTHealth)  
  - Email: [yu.bin.chen@uth.tmc.edu](mailto:yu.bin.chen@uth.tmc.edu)  
  - GitHub: [@ychen45edu](https://github.com/ychen45edu)

- **Tru Cao**  
  - The University of Texas Health Science Center at Houston (UTHealth)  
  - Email: [tru.cao@uth.tmc.edu](mailto:tru.cao@uth.tmc.edu)  

For questions regarding database schemas, scripts, or reproducibility requests, please open an issue in this repository or contact the authors directly.
