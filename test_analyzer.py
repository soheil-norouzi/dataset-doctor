from pathlib import Path

from dataset_doctor.analyzers.csv import analyze_csv


result = analyze_csv(
    Path("test_dataset/data.csv")
)


print(result)