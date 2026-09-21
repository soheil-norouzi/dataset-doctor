from pathlib import Path

import pandas as pd

from dataset_doctor.models.analysis import AnalysisResult


def analyze_csv(
    path: Path
) -> AnalysisResult:
    """
    Analyze CSV files.
    """

    dataframe = pd.read_csv(path)


    return AnalysisResult(
        file_type="CSV",
        details={
            "rows": len(dataframe),
            "columns": len(dataframe.columns),
            "missing_values": int(
                dataframe.isna().sum().sum()
            ),
        },
    )