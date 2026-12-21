# Batch 16 – Fuzzy Entity Matching

## Project Overview

A configuration-driven Python application for pharmaceutical vendor entity standardization using regex normalization, exact string matching and RapidFuzz-based approximate string matching.

## Business Objective

Pharmaceutical procurement systems frequently receive invoices containing inconsistent vendor names, spelling mistakes, abbreviations and corporate suffixes. This application standardizes vendor names against a verified master reference to improve financial reporting and data quality.

## Technologies Used

- Python 3.10+
- Pandas
- RapidFuzz
- Regular Expressions
- PostgreSQL
- SQLAlchemy
- ConfigParser
- Python Logging
- Git and GitHub

## Functional Implementation

### Part A – Configuration and Logging

- External configuration management.
- Input file validation.
- PostgreSQL connectivity.
- SQL schema initialization.
- Persistent timestamp-based logging.

### Part B – Regex Normalization

- Lowercase conversion.
- Abbreviation expansion.
- Corporate suffix removal.
- Punctuation removal.
- Whitespace normalization.

### Part C – Fuzzy Matching

- Normalized master vendor lookup.
- Exact string matching.
- RapidFuzz extractOne().
- Token sort ratio similarity scoring.
- Configurable threshold-based routing.

### Part D – Persistence and Validation

- Idempotent PostgreSQL loading.
- Manual review CSV generation.
- Atomic database transactions.
- Record-level validation.
- Vendor-wise financial summaries.

## Project Structure

- config/ – Runtime configuration and example settings.
- data/incoming/ – Master vendor and raw invoice datasets.
- sql/ – Database schema initialization.
- src/ – Python implementation.
- output/ – Generated manual review CSV.
- logs/ – Persistent execution log.

## Setup Instructions

1. Install the required dependencies using `python -m pip install -r requirements.txt`.
2. Copy `config/settings.example.ini` to `config/settings.ini`.
3. Update PostgreSQL credentials.
4. Ensure the configured PostgreSQL database exists.
5. Execute `python src/standardize_vendors.py`.

## Expected Results

| Metric | Count |
|---|---:|
| Total invoices | 8 |
| Exact matches | 3 |
| Fuzzy automated matches | 3 |
| Total database records | 6 |
| Manual review records | 2 |

## Output Locations

- Database table: `stg_standardized_vendor_invoices`
- Manual review CSV: `output/manual_review_vendors.csv`
- Execution log: `logs/fuzzy_matching.log`

## Data Quality and Engineering Standards

- Configurable similarity threshold of 85.0.
- Defensive handling of matching results.
- Input schema validation.
- Duplicate identifier validation.
- Transactional database loading.
- Field-level database validation.
- No hardcoded database credentials.
- No console print statements.

## Git Branch

`feature/fuzzy-entity-matching`

## Author

Aakarshana R

Batch 16 – Python Pre-Engagement Training

Task 6 – Fuzzy String Matching and Entity Standardization