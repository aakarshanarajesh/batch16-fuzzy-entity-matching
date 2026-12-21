
# =====================================================================
# Script Name  : standardize_vendors.py
# Objective    : Standardize raw vendor invoice names using regex
#                normalization and fuzzy string matching.
# Created By   : Aakarshana R
# Created Date : 21/12/2026
# Modified By  : Aakarshana R
# Modified Date: 21/12/2026
# Comments     : Batch 16 Python Task 6 - Fuzzy Entity Matching
# =====================================================================


# =====================================================================
# PSEUDOCODE
# =====================================================================
# Step 1: Load external configuration and initialize logging.
# Step 2: Establish PostgreSQL database connection.
# Step 3: Execute SQL schema initialization script.
# Step 4: Read and validate master vendor and raw invoice CSV files.
# Step 5: Normalize master vendor names and create lookup dictionary.
# Step 6: Perform exact and fuzzy matching on raw invoice names.
# Step 7: Route records based on configured similarity threshold.
# Step 8: Export manual review records and load auto-matched records.
# Step 9: Validate database records and log execution summary.
# =====================================================================


# =====================================================================
# IMPORT REQUIRED LIBRARIES
# =====================================================================

import sys
import re
import math
import logging
import configparser

import pandas as pd

from pathlib import Path
from datetime import datetime

from rapidfuzz import process, fuzz

from sqlalchemy import create_engine
from sqlalchemy.engine import URL


# =====================================================================
# PART A: CONFIGURATION, LOGGING AND SCHEMA INITIALIZATION
# =====================================================================

# User-defined variables for project paths.

base_dir = Path(__file__).resolve().parent.parent

project_folder_name = base_dir.name

script_name = Path(__file__).name

config_path = base_dir / "config" / "settings.ini"


# Destination columns for auto-matched invoices.

matched_columns = [
    "invoice_id",
    "raw_vendor_name",
    "matched_vendor_id",
    "matched_vendor_name",
    "similarity_score",
    "match_method",
    "invoice_amount_usd",
    "invoice_date"
]


# Destination columns for manual review invoices.

review_columns = [
    "invoice_id",
    "raw_vendor_name",
    "invoice_amount_usd",
    "invoice_date",
    "candidate_vendor_id",
    "candidate_vendor_name",
    "similarity_score",
    "match_method"
]


# ---------------------------------------------------------------------
# User-defined Function 1: load_configuration
# Objective: Read external runtime configuration.
# ---------------------------------------------------------------------

def load_configuration():

    # ConfigParser is a standard Python library class.

    config = configparser.ConfigParser(
        interpolation=None
    )

    loaded_files = config.read(
        config_path,
        encoding="utf-8"
    )

    if not loaded_files:

        raise FileNotFoundError(
            f"Configuration file not found: {config_path}"
        )

    required_sections = [
        "database",
        "paths",
        "matching"
    ]

    for section in required_sections:

        if section not in config:

            raise ValueError(
                f"Missing configuration section: {section}"
            )

    return config


# ---------------------------------------------------------------------
# User-defined Function 2: setup_logging
# Objective: Configure terminal and persistent file logging.
# ---------------------------------------------------------------------

def setup_logging(config):

    log_file = base_dir / config["paths"]["log_file"]

    manual_review_csv = (
        base_dir / config["paths"]["manual_review_csv"]
    )

    # mkdir creates directories if they do not exist.

    log_file.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    manual_review_csv.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    logging.basicConfig(

        level=logging.INFO,

        format="%(asctime)s | %(levelname)s | %(message)s",

        datefmt="%Y-%m-%d %H:%M:%S",

        handlers=[

            logging.FileHandler(
                log_file,
                mode="a",
                encoding="utf-8"
            ),

            logging.StreamHandler(sys.stdout)

        ],

        force=True

    )

    return log_file


# ---------------------------------------------------------------------
# User-defined Function 3: log_dataframe
# Objective: Display complete DataFrame contents through logging.
# ---------------------------------------------------------------------

def log_dataframe(title, dataframe):

    logging.info(title)

    if dataframe.empty:

        logging.info("No records available.")

        return

    # to_string converts the DataFrame into readable text.
    # splitlines separates the output into individual lines.

    for line in dataframe.to_string(
        index=False
    ).splitlines():

        logging.info(line)


# ---------------------------------------------------------------------
# User-defined Function 4: read_input_files
# Objective: Read and validate the two input CSV files.
# ---------------------------------------------------------------------

def read_input_files(master_csv, invoices_csv):

    # File-level validation.

    for file_path in [master_csv, invoices_csv]:

        if not file_path.is_file():

            raise FileNotFoundError(
                f"Input file not found: {file_path}"
            )

        if file_path.stat().st_size == 0:

            raise ValueError(
                f"Input file is empty: {file_path}"
            )

    # read_csv is a Pandas library function.

    master_df = pd.read_csv(
        master_csv,
        dtype={
            "vendor_id": "string",
            "vendor_name": "string"
        }
    )

    invoices_df = pd.read_csv(
        invoices_csv,
        dtype={
            "invoice_id": "string",
            "raw_vendor_name": "string"
        }
    )

    master_required_columns = {
        "vendor_id",
        "vendor_name",
        "country"
    }

    invoice_required_columns = {
        "invoice_id",
        "raw_vendor_name",
        "invoice_amount_usd",
        "invoice_date"
    }

    # issubset checks whether required columns exist.

    if not master_required_columns.issubset(
        master_df.columns
    ):

        raise ValueError(
            "Master vendor CSV has missing columns."
        )

    if not invoice_required_columns.issubset(
        invoices_df.columns
    ):

        raise ValueError(
            "Raw invoice CSV has missing columns."
        )

    if master_df.empty or invoices_df.empty:

        raise ValueError(
            "Input datasets must contain records."
        )

    # Clean identifier columns.

    master_df["vendor_id"] = (
        master_df["vendor_id"].str.strip()
    )

    invoices_df["invoice_id"] = (
        invoices_df["invoice_id"].str.strip()
    )

    # Validate required text fields.

    for dataframe, columns in [

        (master_df, ["vendor_id", "vendor_name"]),

        (invoices_df, ["invoice_id", "raw_vendor_name"])

    ]:

        for column in columns:

            if (
                dataframe[column].isna().any()
                or
                dataframe[column].str.strip().eq("").any()
            ):

                raise ValueError(
                    f"Missing required values in {column}"
                )

    # Validate unique identifiers.

    if master_df["vendor_id"].duplicated().any():

        raise ValueError(
            "Duplicate master vendor IDs found."
        )

    if invoices_df["invoice_id"].duplicated().any():

        raise ValueError(
            "Duplicate invoice IDs found."
        )

    # Convert invoice amount to numeric.

    invoices_df["invoice_amount_usd"] = pd.to_numeric(

        invoices_df["invoice_amount_usd"],

        errors="coerce"

    )

    if not invoices_df["invoice_amount_usd"].map(
        lambda amount: math.isfinite(amount)
        and amount >= 0
    ).all():

        raise ValueError(
            "Invalid invoice amount detected."
        )

    # Convert invoice date to date format.

    invoices_df["invoice_date"] = pd.to_datetime(

        invoices_df["invoice_date"],

        format="%Y-%m-%d",

        errors="coerce"

    ).dt.date

    if invoices_df["invoice_date"].isna().any():

        raise ValueError(
            "Invalid invoice date detected."
        )

    logging.info(
        "Master vendor records: %d",
        len(master_df)
    )

    logging.info(
        "Raw invoice records: %d",
        len(invoices_df)
    )

    log_dataframe(
        "MASTER VENDOR DATA:",
        master_df
    )

    log_dataframe(
        "RAW INVOICE DATA:",
        invoices_df
    )

    return master_df, invoices_df


# =====================================================================
# PART B: REGEX NORMALIZATION ARCHITECTURE
# =====================================================================


# ---------------------------------------------------------------------
# User-defined Function 5: normalize_vendor_name
# Objective: Remove lexical noise from vendor names.
# ---------------------------------------------------------------------

def normalize_vendor_name(text: str) -> str:

    # Convert to lowercase and remove boundary whitespace.

    text = text.lower().strip()

    # Expand common industry abbreviations.

    text = re.sub(
        r"\bpharma\b",
        "pharmaceuticals",
        text
    )

    text = re.sub(
        r"\bres\b",
        "research",
        text
    )

    # Remove corporate legal entity designations.
    # Word boundaries prevent partial word replacements.

    text = re.sub(

        r"\b(pvt|private|ltd|limited|inc|incorporated|"
        r"llc|llp|corp|corporation|ag|gmbh)\b",

        "",

        text

    )

    # Remove punctuation and non-alphanumeric characters.

    text = re.sub(
        r"[^a-z0-9\s]",
        " ",
        text
    )

    # Collapse multiple spaces into one space.

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# =====================================================================
# PART C: FUZZY MATCHING ENGINE AND THRESHOLD ROUTING
# =====================================================================


# ---------------------------------------------------------------------
# User-defined Function 6: build_master_lookup
# Objective: Create normalized master vendor reference dictionary.
# ---------------------------------------------------------------------

def build_master_lookup(master_df):

    master_lookup = {}

    # itertuples iterates through DataFrame rows.

    for row in master_df.itertuples(index=False):

        normalized_name = normalize_vendor_name(
            row.vendor_name
        )

        if not normalized_name:

            raise ValueError(
                f"Empty normalized master name: {row.vendor_id}"
            )

        # Prevent two master vendors from silently sharing a key.

        if normalized_name in master_lookup:

            raise ValueError(
                f"Duplicate normalized master name: "
                f"{normalized_name}"
            )

        master_lookup[normalized_name] = (

            row.vendor_id,

            row.vendor_name

        )

        logging.info(

            "Master normalization: %s -> %s",

            row.vendor_name,

            normalized_name

        )

    if not master_lookup:

        raise ValueError(
            "Master vendor lookup is empty."
        )

    logging.info(
        "Master lookup created with %d vendors.",
        len(master_lookup)
    )

    return master_lookup


# ---------------------------------------------------------------------
# User-defined Function 7: match_vendor_invoices
# Objective: Perform exact and fuzzy matching and route invoices.
# ---------------------------------------------------------------------

def match_vendor_invoices(

    invoices_df,

    master_lookup,

    auto_match_threshold

):

    matched_records = []

    manual_review_records = []

    # Convert dictionary keys into a list of matching choices.

    master_choices = list(master_lookup.keys())

    for row in invoices_df.itertuples(index=False):

        raw_vendor_name = row.raw_vendor_name

        normalized_name = normalize_vendor_name(
            raw_vendor_name
        )

        logging.info(

            "Processing invoice %s | Raw: %s | Normalized: %s",

            row.invoice_id,

            raw_vendor_name,

            normalized_name

        )

        candidate_id = None

        candidate_name = None

        similarity_score = 0.0

        match_method = "REJECTED"

        # -------------------------------------------------------------
        # Business Logic 1: Exact matching
        # -------------------------------------------------------------

        if normalized_name in master_lookup:

            candidate_id, candidate_name = (
                master_lookup[normalized_name]
            )

            similarity_score = 100.0

            match_method = "EXACT"

        # -------------------------------------------------------------
        # Business Logic 2: Fuzzy matching
        # -------------------------------------------------------------

        elif normalized_name:

            # extractOne returns the closest matching string,
            # its similarity score and its index.

            result = process.extractOne(

                normalized_name,

                master_choices,

                scorer=fuzz.token_sort_ratio

            )

            # Defensive lookup before tuple unpacking.

            if result is not None:

                matched_key, score, match_index = result

                similarity_score = round(
                    float(score),
                    2
                )

                candidate_id, candidate_name = (
                    master_lookup[matched_key]
                )

                match_method = "FUZZY"

        # -------------------------------------------------------------
        # Business Logic 3: Threshold-based routing
        # -------------------------------------------------------------

        if (

            candidate_id is not None

            and similarity_score >= auto_match_threshold

        ):

            matched_records.append({

                "invoice_id": row.invoice_id,

                "raw_vendor_name": raw_vendor_name,

                "matched_vendor_id": candidate_id,

                "matched_vendor_name": candidate_name,

                "similarity_score": similarity_score,

                "match_method": match_method,

                "invoice_amount_usd": row.invoice_amount_usd,

                "invoice_date": row.invoice_date

            })

            logging.info(

                "AUTO_MATCHED | %s | %s | %.2f | %s",

                row.invoice_id,

                candidate_name,

                similarity_score,

                match_method

            )

        else:

            manual_review_records.append({

                "invoice_id": row.invoice_id,

                "raw_vendor_name": raw_vendor_name,

                "invoice_amount_usd": row.invoice_amount_usd,

                "invoice_date": row.invoice_date,

                "candidate_vendor_id": candidate_id,

                "candidate_vendor_name": candidate_name,

                "similarity_score": similarity_score,

                "match_method": "REJECTED"

            })

            logging.warning(

                "MANUAL_REVIEW | %s | Candidate: %s | Score: %.2f",

                row.invoice_id,

                candidate_name,

                similarity_score

            )

    # Explicit columns preserve the structure even if a list is empty.

    matched_df = pd.DataFrame(

        matched_records,

        columns=matched_columns

    )

    manual_review_df = pd.DataFrame(

        manual_review_records,

        columns=review_columns

    )

    log_dataframe(

        "AUTO-MATCHED INVOICE RECORDS:",

        matched_df

    )

    log_dataframe(

        "MANUAL REVIEW INVOICE RECORDS:",

        manual_review_df

    )

    return matched_df, manual_review_df


# =====================================================================
# PART D: PERSISTENCE, REVIEW QUEUE EXPORT AND VALIDATION
# =====================================================================


# ---------------------------------------------------------------------
# User-defined Function 8: export_manual_review
# Objective: Export low-confidence records to manual review CSV.
# ---------------------------------------------------------------------

def export_manual_review(

    manual_review_df,

    manual_review_csv

):

    manual_review_csv.parent.mkdir(

        parents=True,

        exist_ok=True

    )

    manual_review_df.to_csv(

        manual_review_csv,

        index=False,

        encoding="utf-8",

        float_format="%.2f"

    )

    # Read exported CSV to validate record count.

    exported_df = pd.read_csv(manual_review_csv)

    if len(exported_df) != len(manual_review_df):

        raise RuntimeError(
            "Manual review CSV record count mismatch."
        )

    logging.info(

        "Manual review CSV exported: %s",

        manual_review_csv

    )

    logging.info(

        "Manual review records exported: %d",

        len(manual_review_df)

    )


# ---------------------------------------------------------------------
# User-defined Function 9: persist_matched_records
# Objective: Perform idempotent database loading.
# ---------------------------------------------------------------------

def persist_matched_records(conn, matched_df):

    # Clear previous staging records before reloading.

    conn.exec_driver_sql(

        "TRUNCATE TABLE stg_standardized_vendor_invoices"

    )

    logging.info(
        "Previous staging records cleared."
    )

    if not matched_df.empty:

        matched_df.to_sql(

            name="stg_standardized_vendor_invoices",

            con=conn,

            if_exists="append",

            index=False,

            method="multi"

        )

    logging.info(

        "Auto-matched records inserted: %d",

        len(matched_df)

    )


# ---------------------------------------------------------------------
# User-defined Function 10: validate_results
# Objective: Verify routing counts and database field values.
# ---------------------------------------------------------------------

def validate_results(

    conn,

    invoices_df,

    matched_df,

    manual_review_df,

    auto_match_threshold

):

    total_invoices = len(invoices_df)

    matched_count = len(matched_df)

    review_count = len(manual_review_df)

    # Verify all invoices were routed exactly once.

    source_ids = set(invoices_df["invoice_id"])

    matched_ids = set(matched_df["invoice_id"])

    review_ids = set(manual_review_df["invoice_id"])

    if (

        matched_count + review_count != total_invoices

        or matched_ids.intersection(review_ids)

        or matched_ids.union(review_ids) != source_ids

    ):

        raise RuntimeError(
            "Invoice routing validation failed."
        )

    # Verify all accepted scores satisfy the threshold.

    if not (

        matched_df["similarity_score"] >= auto_match_threshold

    ).all():

        raise RuntimeError(
            "Sub-threshold record found in auto-matched data."
        )

    # Verify review records do not satisfy the threshold.

    if not (

        manual_review_df["similarity_score"] < auto_match_threshold

    ).all():

        raise RuntimeError(
            "Invalid score found in manual review queue."
        )

    # Count exact matches.

    exact_count = int(

        (matched_df["match_method"] == "EXACT").sum()

    )

    # Count fuzzy automated matches.

    fuzzy_count = int(

        (matched_df["match_method"] == "FUZZY").sum()

    )

    if exact_count + fuzzy_count != matched_count:

        raise RuntimeError(
            "Match method validation failed."
        )

    # Retrieve actual database record count.

    database_count = conn.exec_driver_sql(

        """
        SELECT COUNT(*)
        FROM stg_standardized_vendor_invoices
        """

    ).scalar_one()

    if database_count != matched_count:

        raise RuntimeError(
            "Database record count mismatch."
        )

    # Retrieve database records for field-level validation.

    database_df = pd.read_sql_query(

        """
        SELECT *
        FROM stg_standardized_vendor_invoices
        ORDER BY invoice_id
        """,

        con=conn

    )

    expected_df = matched_df.sort_values(

        "invoice_id"

    ).reset_index(drop=True)

    actual_df = database_df[

        matched_columns

    ].reset_index(drop=True)

    # Standardize date representation for comparison.

    expected_df["invoice_date"] = pd.to_datetime(

        expected_df["invoice_date"]

    ).dt.date

    actual_df["invoice_date"] = pd.to_datetime(

        actual_df["invoice_date"]

    ).dt.date

    # Compare individual field values.

    pd.testing.assert_frame_equal(

        expected_df,

        actual_df,

        check_dtype=False,

        check_exact=False,

        rtol=0,

        atol=0.000001

    )

    log_dataframe(

        "FINAL DATABASE RECORDS:",

        database_df

    )

    # Generate vendor-level financial summary.

    vendor_summary = pd.read_sql_query(

        """
        SELECT
            matched_vendor_id,
            matched_vendor_name,
            COUNT(*) AS invoice_count,
            SUM(invoice_amount_usd) AS total_invoice_amount_usd
        FROM stg_standardized_vendor_invoices
        GROUP BY
            matched_vendor_id,
            matched_vendor_name
        ORDER BY matched_vendor_id
        """,

        con=conn

    )

    log_dataframe(

        "VENDOR-WISE INVOICE SUMMARY:",

        vendor_summary

    )

    # Generate execution summary.

    execution_summary = pd.DataFrame({

        "metric": [

            "Total invoices processed",

            "Exact matches",

            "Fuzzy automated matches",

            "Total auto-matched records",

            "Manual review records",

            "Database records"

        ],

        "count": [

            total_invoices,

            exact_count,

            fuzzy_count,

            matched_count,

            review_count,

            database_count

        ]

    })

    log_dataframe(

        "EXECUTION SUMMARY:",

        execution_summary

    )

    logging.info(
        "Routing and database validation successful."
    )


# =====================================================================
# MAIN EXECUTION FUNCTION
# =====================================================================


# ---------------------------------------------------------------------
# User-defined Function 11: main
# Objective: Control the complete entity standardization pipeline.
# ---------------------------------------------------------------------

def main():

    engine = None

    current_step = 1

    start_time = datetime.now().strftime(
        "%d/%m/%Y %H:%M:%S"
    )

    # Temporary console logging for configuration startup errors.

    logging.basicConfig(

        level=logging.INFO,

        format="%(asctime)s | %(levelname)s | %(message)s",

        datefmt="%Y-%m-%d %H:%M:%S",

        stream=sys.stdout

    )

    try:

        # =============================================================
        # STEP 1: CONFIGURATION AND LOGGING
        # =============================================================

        config = load_configuration()

        log_file = setup_logging(config)

        logging.info("=" * 100)

        logging.info(
            "Project: %s",
            project_folder_name
        )

        logging.info(

            "%s started at %s",

            script_name,

            start_time

        )

        logging.info(
            "step_1: Configuration loading started."
        )

        db_host = config["database"]["host"]

        db_port = config.getint(
            "database",
            "port"
        )

        db_name = config["database"]["dbname"]

        db_user = config["database"]["user"]

        db_password = config["database"]["password"]

        master_csv = (

            base_dir / config["paths"]["master_vendors_csv"]

        )

        invoices_csv = (

            base_dir / config["paths"]["raw_invoices_csv"]

        )

        sql_init_file = (

            base_dir / config["paths"]["sql_init_file"]

        )

        manual_review_csv = (

            base_dir / config["paths"]["manual_review_csv"]

        )

        auto_match_threshold = config.getfloat(

            "matching",

            "auto_match_threshold"

        )

        if not (

            math.isfinite(auto_match_threshold)

            and 0 < auto_match_threshold <= 100

        ):

            raise ValueError(
                "Matching threshold must be greater than 0 and at most 100."
            )

        logging.info(

            "step_1 completed: Configuration loaded from %s",

            config_path

        )

        logging.info(

            "Auto-match threshold: %.2f",

            auto_match_threshold

        )

        logging.info(
            "Log file: %s",
            log_file
        )

        # =============================================================
        # STEP 2: DATABASE CONNECTION
        # =============================================================

        current_step = 2

        logging.info(
            "step_2: Database connection started."
        )

        database_url = URL.create(

            drivername="postgresql+psycopg2",

            username=db_user,

            password=db_password,

            host=db_host,

            port=db_port,

            database=db_name

        )

        engine = create_engine(database_url)

        with engine.connect() as conn:

            conn.exec_driver_sql("SELECT 1")

        logging.info(

            "step_2 completed: Connected to %s.",

            db_name

        )

        # =============================================================
        # STEP 3: SCHEMA INITIALIZATION
        # =============================================================

        current_step = 3

        logging.info(
            "step_3: Schema initialization started."
        )

        sql_script = sql_init_file.read_text(

            encoding="utf-8"

        )

        if not sql_script.strip():

            raise ValueError(
                "SQL initialization file is empty."
            )

        with engine.begin() as conn:

            conn.exec_driver_sql(sql_script)

        logging.info(
            "step_3 completed: Database table initialized."
        )

        # =============================================================
        # STEP 4: INPUT FILE READING AND VALIDATION
        # =============================================================

        current_step = 4

        logging.info(
            "step_4: Input file validation started."
        )

        master_df, invoices_df = read_input_files(

            master_csv,

            invoices_csv

        )

        logging.info(
            "step_4 completed: Input datasets validated."
        )

        # =============================================================
        # STEP 5: MASTER VENDOR NORMALIZATION
        # =============================================================

        current_step = 5

        logging.info(
            "step_5: Master vendor normalization started."
        )

        master_lookup = build_master_lookup(master_df)

        logging.info(
            "step_5 completed: Master lookup created."
        )

        # =============================================================
        # STEP 6: EXACT AND FUZZY MATCHING
        # =============================================================

        current_step = 6

        logging.info(
            "step_6: Vendor matching started."
        )

        matched_df, manual_review_df = match_vendor_invoices(

            invoices_df,

            master_lookup,

            auto_match_threshold

        )

        logging.info(
            "step_6 completed: Vendor matching completed."
        )

        # =============================================================
        # STEP 7: THRESHOLD ROUTING SUMMARY
        # =============================================================

        current_step = 7

        logging.info(
            "step_7: Threshold routing verification started."
        )

        if (

            len(matched_df) + len(manual_review_df)

            != len(invoices_df)

        ):

            raise RuntimeError(
                "Invoice routing count mismatch."
            )

        logging.info(

            "Auto-matched records: %d",

            len(matched_df)

        )

        logging.info(

            "Manual review records: %d",

            len(manual_review_df)

        )

        logging.info(
            "step_7 completed: Threshold routing verified."
        )

        # =============================================================
        # STEP 8: CSV EXPORT AND DATABASE LOADING
        # =============================================================

        current_step = 8

        logging.info(
            "step_8: CSV export and database loading started."
        )

        export_manual_review(

            manual_review_df,

            manual_review_csv

        )

        # Atomic transaction for database loading and validation.

        with engine.begin() as conn:

            persist_matched_records(

                conn,

                matched_df

            )

            logging.info(

                "step_8 completed: Records inserted "
                "within transaction."

            )

            # =========================================================
            # STEP 9: FINAL VALIDATION AND EXECUTION SUMMARY
            # =========================================================

            current_step = 9

            logging.info(
                "step_9: Final validation started."
            )

            validate_results(

                conn,

                invoices_df,

                matched_df,

                manual_review_df,

                auto_match_threshold

            )

        logging.info(

            "step_9 completed: Validation successful "
            "and database transaction committed."

        )

        return 0

    except Exception as error:

        logging.error(

            "step_%d failed: %s",

            current_step,

            error

        )

        if current_step in [8, 9]:

            logging.error(

                "Loading or validation did not complete. "
                "Check transaction status and review CSV."

            )

        logging.error(

            "%s failed at %s",

            script_name,

            datetime.now().strftime(
                "%d/%m/%Y %H:%M:%S"
            )

        )

        return 1

    finally:

        if engine is not None:

            engine.dispose()


# =====================================================================
# SCRIPT ENTRY POINT
# =====================================================================

if __name__ == "__main__":

    exit_code = main()

    if exit_code == 0:

        logging.info(

            "%s completed successfully at %s",

            script_name,

            datetime.now().strftime(
                "%d/%m/%Y %H:%M:%S"
            )

        )

    logging.info("=" * 100)

    sys.exit(exit_code)
