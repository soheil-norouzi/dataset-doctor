import numpy as np

from dataset_doctor.analyzers.numpy import analyze_numpy


def test_npy_shape_dtype_and_statistics(make_npy):
    details = analyze_numpy(make_npy(np.arange(10, dtype=np.float64))).details

    assert details["format"] == "NPY"
    assert details["array_count"] == 1

    info = details["arrays"]["array"]
    assert info["shape"] == [10]
    assert info["dtype"] == "float64"
    assert info["ndim"] == 1
    assert info["size"] == 10
    assert info["min"] == 0.0
    assert info["max"] == 9.0
    assert info["median"] == 4.5
    assert info["sampled"] is False
    assert set(info["percentiles"]) == {"p1", "p5", "p25", "p50", "p75", "p95", "p99"}


def test_nan_and_infinity_are_counted_and_flagged(make_npy):
    array = np.array([1.0, np.nan, np.inf, -np.inf, 0.0])

    result = analyze_numpy(make_npy(array))
    info = result.details["arrays"]["array"]

    assert info["nan_count"] == 1
    assert info["inf_count"] == 2
    assert info["zero_count"] == 1
    # NaN/Infinity are excluded, otherwise every statistic would be NaN
    assert info["mean"] == 0.5
    assert any("NaN" in warning for warning in result.warnings)
    assert any("infinite" in warning for warning in result.warnings)


def test_integer_arrays_report_zero_and_negative_counts(make_npy):
    info = analyze_numpy(make_npy(np.array([0, -5, 7, 0]))).details["arrays"]["array"]

    assert info["zero_count"] == 2
    assert info["negative_count"] == 1
    assert info["nan_count"] == 0
    assert info["inf_count"] == 0


def test_npz_archive_describes_each_array(tmp_path):
    path = tmp_path / "bundle.npz"
    np.savez(path, signal=np.zeros(4), labels=np.array([1, 0]))

    details = analyze_numpy(path).details

    assert details["format"] == "NPZ"
    assert details["array_count"] == 2
    assert details["arrays"]["signal"]["shape"] == [4]
    assert details["arrays"]["labels"]["shape"] == [2]


def test_boolean_arrays_report_true_and_false_counts(make_npy):
    array = np.array([True, False, True])

    info = analyze_numpy(make_npy(array)).details["arrays"]["array"]

    assert info["true_count"] == 2
    assert info["false_count"] == 1


def test_string_arrays_report_uniqueness_and_lengths(make_npy):
    array = np.array(["a", "bb", ""])

    info = analyze_numpy(make_npy(array)).details["arrays"]["array"]

    assert info["unique"] == 3
    assert info["empty_count"] == 1
    assert info["min_length"] == 1
    assert info["max_length"] == 2


def test_large_arrays_are_sampled_deterministically(make_npy):
    path = make_npy(np.arange(1000, dtype=np.float32))

    first = analyze_numpy(path, sample_size=100).details["arrays"]["array"]
    second = analyze_numpy(path, sample_size=100).details["arrays"]["array"]

    assert first["sampled"] is True
    assert first["sample_size"] == 100
    assert first["mean"] == second["mean"]


def test_special_value_counts_are_exact_even_when_sampled(make_npy):
    array = np.zeros(1000, dtype=np.float64)
    array[500] = np.nan

    info = analyze_numpy(make_npy(array), sample_size=10).details["arrays"]["array"]

    assert info["sampled"] is True
    assert info["nan_count"] == 1


def test_empty_array_is_described_with_a_warning(make_npy):
    result = analyze_numpy(make_npy(np.array([], dtype=np.float64)))

    info = result.details["arrays"]["array"]
    assert info["size"] == 0
    assert any("no elements" in warning for warning in result.warnings)


def test_object_arrays_are_refused_because_loading_pickles_is_unsafe(tmp_path):
    """An object array would need unpickling, which could run arbitrary code."""
    path = tmp_path / "objects.npz"
    np.savez(path, records=np.array([{"a": 1}], dtype=object))

    result = analyze_numpy(path)

    assert not result.ok
    assert "allow_pickle" in result.error


def test_object_npy_arrays_fail_without_raising(make_npy):
    path = make_npy(np.array([{"a": 1}], dtype=object))

    result = analyze_numpy(path)

    assert not result.ok
    assert "ValueError" in result.error


def test_invalid_npy_file_fails_without_raising(tmp_path):
    path = tmp_path / "broken.npy"
    path.write_bytes(b"definitely not a numpy file")

    result = analyze_numpy(path)

    assert not result.ok
    assert "ValueError" in result.error or "OSError" in result.error
