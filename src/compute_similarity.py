import os
import sqlite3
import pandas as pd
import item_item_matrix as iim_5f
import numpy as np


class LargeScale5Features:
    """
    Manages author dataset loading from historical and test sets CSVs, SQLite metadata retrieval,
    and pairwise similarity scoring for a single author.
    """

    def __init__(self, author_id, db_path="sample.db"):
        """
        Initializes the scorer for a specific author.

        Args:
            author_id (str | int): Target author identifier.
            db_path (str): Path to the SQLite database.
        """
        self.id = str(author_id).strip()
        self.db_path = db_path

    def _read_and_filter_csv(self, csv_path, only_true_labels=False):
        """
        Loads a CSV, filters for current author.

        Args:
            csv_path (str): Path to `historical_set.csv` or `test.csv`.
            only_true_labels (bool): If True and a `label` column exists, retains
                only rows where `label` equals 'TRUE' (case-insensitive).

        Returns:
            pd.DataFrame: Filtered and deduplicated subset for `self.id`.
        """
        df = pd.read_csv(csv_path)
        df["author_id"] = df["author_id"].astype(str).str.strip()
        sub = df[df["author_id"] == self.id].copy()

        # Keep only verified positive examples when loading testing data
        if only_true_labels and "label" in sub.columns:
            sub = sub[sub["label"].astype(str).str.strip().str.upper() == "TRUE"]

        sub["gse_id"] = sub["gse_id"].astype(str).str.strip()
        return sub.drop_duplicates(subset=["gse_id"])

    def load_historical_test_from_csv(
        self, historical_csv_path="historical_set.csv", test_csv_path="test.csv"
    ):
        """
        Extracts deduplicated historical/test series lists and ground-truth test labels.

        Args:
            historical_csv_path (str): Path to the historical split CSV.
            test_csv_path (str): Path to the testing split CSV.

        Returns:
            tuple[list[str], list[str], dict[str, bool]]:
                - `historical_ls`: Positive historical `gse_id` list.
                - `test_ls`: Candidate testing `gse_id` list.
                - `test_label_map`: Mapping of test `gse_id` -> boolean ground truth.
        """
        historical_sub = self._read_and_filter_csv(
            historical_csv_path, only_true_labels=True
        )
        test_sub = self._read_and_filter_csv(test_csv_path, only_true_labels=False)

        # Build lookup dictionary for ground-truth test labels if available
        test_label_map = {}
        if "label" in test_sub.columns:
            bool_labels = (
                test_sub["label"].astype(str).str.strip().str.upper() == "TRUE"
            )
            test_label_map = dict(zip(test_sub["gse_id"], bool_labels))

        return (
            historical_sub["gse_id"].tolist(),
            test_sub["gse_id"].tolist(),
            test_label_map,
        )

    def fetch_series_metadata(self, gse_ids):
        """
        Fetches metadata for all required series IDs in a single SQL query

        Args:
            gse_ids (list[str]): Combined list of historical and test GEO Series IDs.

        Returns:
            dict[str, dict]: Mapping of `series_id` -> metadata dict with keys
                `series_id`, `title`, `organism`, `experiment`, `summary`, `design`.
        """
        unique_ids = list(set(gse_ids))
        if not unique_ids:
            return {}

        placeholders = ",".join("?" for _ in unique_ids)
        sql = f"""
            SELECT series_id, title, organism, experiment, summary, design
            FROM series
            WHERE series_id IN ({placeholders})
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(sql, unique_ids).fetchall()

        return {row["series_id"]: dict(row) for row in rows}

    @staticmethod
    def calculate_pair_scores(historical_meta, test_meta):
        """
        Computes 5-feature and 3-feature similarity aggregations on scalar values.

        Args:
            historical_meta (dict): Metadata dictionary for the historical series.
            test_meta (dict): Metadata dictionary for the testing series.

        Returns:
            dict[str, float]: Dictionary containing `5f_min_scores`, `5f_max_scores`,
                `5f_avg_scores`, `3f_avg_scores`, `3f_min_scores`, and `3f_max_scores`.
        """
        # Individual field-level text similarities
        exp_score = iim_5f.similarity_exp(
            historical_meta["experiment"], test_meta["experiment"]
        )
        org_score = iim_5f.similarity_organism(
            historical_meta["organism"], test_meta["organism"]
        )
        sum_score = iim_5f.similarity(historical_meta["summary"], test_meta["summary"])
        des_score = iim_5f.similarity(historical_meta["design"], test_meta["design"])
        tit_score = iim_5f.similarity(historical_meta["title"], test_meta["title"])

        # 3-feature core subset vs. full 5-feature set
        scores_3f = (exp_score, org_score, sum_score)
        scores_5f = (*scores_3f, des_score, tit_score)

        return {
            "5f_min_scores": min(scores_5f),
            "5f_max_scores": max(scores_5f),
            "5f_avg_scores": sum(scores_5f) / 5.0,
            "3f_avg_scores": sum(scores_3f) / 3.0,
            "3f_min_scores": min(scores_3f),
            "3f_max_scores": max(scores_3f),
        }


def compute_all_pairs_df(
    author_id,
    database_path="sample.db",
    historical_csv_path="historical_set.csv",
    test_csv_path="test.csv",
):
    """
    Evaluates all (test_id, historical_id) pairs for a single author and compiles
    similarity scores and labels into a DataFrame.

    Args:
        author_id (str | int): Target author identifier.
        database_path (str): Path to the SQLite database.
        historical_csv_path (str): Path to `historical_set.csv`.
        test_csv_path (str): Path to `test.csv`.

    Returns:
        pd.DataFrame: Pairwise similarity table with `author_id` and boolean `label`.
    """
    pipeline = LargeScale5Features(author_id, database_path)
    historical_ls, test_ls, test_label_map = pipeline.load_historical_test_from_csv(
        historical_csv_path, test_csv_path
    )
    metadata_map = pipeline.fetch_series_metadata(historical_ls + test_ls)

    print(
        f"Calculating similarities for {len(historical_ls)} historical series against {len(test_ls)} test series..."
    )
    results = []

    # Compute Cartesian product of test candidates against known positive historical series
    for gseid_test in test_ls:
        test_meta = metadata_map.get(gseid_test)
        for gseid_historical in historical_ls:
            historical_meta = metadata_map.get(gseid_historical)
            if not historical_meta or not test_meta:
                print(
                    f"[WARN] Missing series metadata in sample.db for pair ({gseid_historical}, {gseid_test}); skipping."
                )
                continue

            row = {"historical": gseid_historical, "test": gseid_test}
            row.update(pipeline.calculate_pair_scores(historical_meta, test_meta))
            results.append(row)

    df = pd.DataFrame(results)
    df["author_id"] = pipeline.id
    df["label"] = (
        df["test"].map(test_label_map).fillna(False).astype(bool)
        if not df.empty
        else pd.Series(dtype=bool)
    )
    return df


def get_unique_authors(historical_csv_path="historical_set.csv"):
    """
    Extracts a clean, deduplicated list of all `author_id` values from `historical_set.csv`.
    Reads only the `author_id` column to minimize memory usage.

    Args:
        historical_csv_path (str): Path to `historical_set.csv`.

    Returns:
        list[str]: Unique author ID strings in order of appearance.
    """
    df = pd.read_csv(historical_csv_path, usecols=["author_id"])
    return (
        df["author_id"]
        .dropna()
        .astype(str)
        .str.strip()
        .drop_duplicates()
        .tolist()
    )


def compute_sim(
    output_dir,
    historical_csv_path,
    test_csv_path,
    database_path,
    output_filename="all_authors_recommendations.csv",
):
    """
    Computes pairwise similarity scores across all authors,
    streaming results to a single combined CSV.

    Args:
        output_dir (str): Directory where the output CSV will be saved.
        historical_csv_path (str): Path to the historical split CSV .
        test_csv_path (str): Path to the test split CSV.
        database_path (str): Path to the SQLite database.
        output_filename (str): Name of the exported CSV file. Defaults to
            `"all_authors_recommendations.csv"`.

    Returns:
        str | None: Absolute/relative path to the written CSV file, or `None` if
            `historical_csv_path` contains no valid `(author_id, gse_id)` rows.
        """
    def load_split(path):
        df = pd.read_csv(path, dtype={"author_id": str, "gse_id": str}).dropna(
            subset=["author_id", "gse_id"]
        )
        df["author_id"] = df["author_id"].str.strip()
        df["gse_id"] = df["gse_id"].str.strip()
        return df.drop_duplicates(subset=["author_id", "gse_id"])

    historical_df = load_split(historical_csv_path)
    test_df = load_split(test_csv_path)
    if historical_df.empty:
        print("[ERROR] No valid author_ids found in historical_set.csv.")
        return None

    labels = test_df.get("label", pd.Series("", index=test_df.index))
    test_df["label_bool"] = (
        labels.fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
        .isin({"TRUE", "1", "1.0"})
    )

    historical_by_author = (
        historical_df.groupby("author_id")["gse_id"].apply(list).to_dict()
    )

    test_by_author = {
        aid: (grp["gse_id"].tolist(), dict(zip(grp["gse_id"], grp["label_bool"])))
        for aid, grp in test_df.groupby("author_id")
    }

    helper = LargeScale5Features(author_id="", db_path=database_path)
    all_gse_ids = (
        pd.concat([historical_df["gse_id"], test_df["gse_id"]]).unique().tolist()
    )
    metadata_map = {
        k: v
        for i in range(0, len(all_gse_ids), 900)
        for k, v in helper.fetch_series_metadata(all_gse_ids[i : i + 900]).items()
    }

    os.makedirs(output_dir, exist_ok=True)
    output_file = os.path.join(output_dir, output_filename)
    total_rows = written_authors = skipped_no_test = skipped_no_meta = 0
    author_ids = list(historical_by_author)

    print(
        f"[INFO] Processing {len(author_ids)} historical authors ({len(test_by_author)} in test_set)..."
    )
    for idx, author_id in enumerate(author_ids, start=1):
        if author_id not in test_by_author:
            skipped_no_test += 1
            continue

        test_ls, test_label_map = test_by_author[author_id]
        results = [
            {
                "historical": g_hist,
                "test": g_test,
                **LargeScale5Features.calculate_pair_scores(
                    metadata_map[g_hist], metadata_map[g_test]
                ),
            }
            for g_test in test_ls
            if g_test in metadata_map
            for g_hist in historical_by_author[author_id]
            if g_hist in metadata_map
        ]

        if not results:
            skipped_no_meta += 1
            continue

        df = pd.DataFrame(results)
        df["author_id"] = author_id
        df["label"] = df["test"].map(test_label_map).fillna(False).astype(bool)

        is_first = written_authors == 0
        df.to_csv(
            output_file, mode="w" if is_first else "a", header=is_first, index=False
        )
        total_rows += len(df)
        written_authors += 1

        if idx % 100 == 0 or idx == len(author_ids):
            print(
                f"[INFO] Processed {idx}/{len(author_ids)} authors ({written_authors} written)..."
            )

    print(f"\n[SUCCESS] Exported {total_rows} rows across {written_authors} authors.")
    print(
        f"[INFO] Skipped — not in test_set: {skipped_no_test} | missing DB metadata: {skipped_no_meta}"
    )
    print(f"[FILE] Saved to: {os.path.abspath(output_file)}\n")
    return output_file


def preaggregate_all(
    csv_path: str, feature_cols: list[str], agg_fns: tuple[str, ...]
) -> pd.DataFrame:
    """
    Read similarity CSV once and compute all aggregations per (author_id, test) in a single pass.

    Args:
        csv_path (str): Path to the combined pairwise similarity CSV file.
        feature_cols (list[str]): Similarity score columns to aggregate
            (e.g., `["5f_min_scores", "5f_max_scores", "5f_avg_scores"]`).
        agg_fns (tuple[str, ...]): Aggregation function names to apply to each
            feature column (e.g., `("min", "max", "mean")`) in dataset level.

    Returns:
        pd.DataFrame: MultiIndex DataFrame indexed by `(author_id, test)` with
            column MultiIndex `("label", "first")` and `(feature_col, agg_fn)`.

    """
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Input file not found: {csv_path}")

    needed_cols = {"author_id", "test", "label", *feature_cols}
    df = pd.read_csv(
        csv_path,
        usecols=lambda c: c in needed_cols,
        dtype={"author_id": str, "test": str, "label": bool},
    )

    present_cols = [col for col in feature_cols if col in df.columns]
    if not present_cols:
        raise ValueError(f"None of the requested feature columns found in {csv_path}")

    agg_dict = {"label": ["first"], **{col: list(agg_fns) for col in present_cols}}
    return df.groupby(["author_id", "test"], sort=False).agg(agg_dict)


def evaluate_thresholds(
    scores: np.ndarray,
    is_pos: np.ndarray,
    feature_col: str,
    agg_label: str,
    thresholds: np.ndarray,
) -> pd.DataFrame:
    """Compute confusion matrix and precision/recall/F1 across thresholds via binary search."""
    valid = ~np.isnan(scores)
    scores = scores[valid]
    is_pos = is_pos[valid]

    n_samples = len(scores)
    order = np.argsort(scores)
    scores_sorted = scores[order]
    pos_sorted = is_pos[order]

    total_pos = int(pos_sorted.sum())
    total_neg = n_samples - total_pos

    # Suffix sum: pos_after[i] = count of positives in scores_sorted[i:]
    pos_after = np.zeros(n_samples + 1, dtype=np.int64)
    if n_samples > 0:
        pos_after[:-1] = np.cumsum(pos_sorted[::-1])[::-1]

    cutoffs = np.searchsorted(scores_sorted, thresholds - 1e-12, side="left")
    tp = pos_after[cutoffs]
    fp = (n_samples - cutoffs) - tp
    fn = total_pos - tp
    tn = total_neg - fp

    precision = np.where((tp + fp) > 0, tp / np.maximum(tp + fp, 1), 1.0)
    recall = np.where((tp + fn) > 0, tp / np.maximum(tp + fn, 1), 0.0)
    f1_score = np.where(
        (precision + recall) > 0,
        2.0 * precision * recall / np.maximum(precision + recall, 1e-12),
        0.0,
    )

    return pd.DataFrame(
        {
            "feature_col": feature_col,
            "agg_fn": agg_label,
            "threshold": thresholds,
            "TP": tp,
            "FP": fp,
            "FN": fn,
            "TN": tn,
            "Recall": recall,
            "Precision": precision,
            "F1_Score": f1_score,
        }
    )


def run_evaluation(
    input_csv: str = "../test/similarity_scores.csv",
    out_path: str = "../test/evaluation",
) -> None:
    """
        Exports threshold-based evaluation metrics (TP, FP, FN, TN, Recall, Precision,
        F1_Score) into separate CSV files for 5-feature and 3-feature score groups.

        Args:
            input_csv (str): Path to the combined pairwise similarity CSV file.
                Defaults to `"../test/similarity_scores.csv"`.
            out_path (str): Root output directory where `5features/` and `3features/`
                subfolders of metric CSVs will be written. Defaults to
                `"../test/evaluation"`.

        Returns:
            None
        """

    feature_groups = {
        "5features": ["5f_min_scores", "5f_max_scores", "5f_avg_scores"],
        "3features": ["3f_min_scores", "3f_max_scores", "3f_avg_scores"],
    }
    all_features = [col for cols in feature_groups.values() for col in cols]
    agg_functions = ("min", "max", "mean")
    thresholds = np.round(np.arange(0.0, 1.05, 0.05), 2)

    agg_df = preaggregate_all(input_csv, all_features, agg_functions)
    is_pos = agg_df[("label", "first")].to_numpy(dtype=bool)

    for folder_name, group_cols in feature_groups.items():
        target_dir = os.path.join(out_path, folder_name)
        os.makedirs(target_dir, exist_ok=True)

        combinations = (
            (agg_fn, feature_col)
            for agg_fn in agg_functions
            for feature_col in group_cols
        )
        for idx, (agg_fn, feature_col) in enumerate(combinations, start=1):
            scores = (
                agg_df[(feature_col, agg_fn)].to_numpy(dtype=float)
                if (feature_col, agg_fn) in agg_df.columns
                else np.array([], dtype=float)
            )
            results = evaluate_thresholds(
                scores, is_pos, feature_col, agg_fn, thresholds
            )
            output_file = os.path.join(target_dir, f"{idx}_{feature_col}_{agg_fn}.csv")
            results.to_csv(output_file, index=False)


if __name__ == "__main__":
    compute_sim(
        output_dir="../test",
        historical_csv_path="../data/historical_and_test/historical_set.csv",
        test_csv_path="../data/historical_and_test/test_set.csv",
        database_path="../test/sample.db",
        output_filename="similarity_scores.csv",
    )
    run_evaluation()