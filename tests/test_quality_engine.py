from dataset_doctor.models.dataset import DatasetInfo
from dataset_doctor.models.quality import Category, QualityFinding, Severity
from dataset_doctor.quality import QualityEngine, QualityThresholds, evaluate
from dataset_doctor.quality.base import QualityCheck
from dataset_doctor.quality.checks import default_checks


class RecordingCheck(QualityCheck):
    """Returns whatever it was handed, so engine behaviour can be tested."""

    name = "recording"
    category = Category.CONSISTENCY

    def __init__(self, findings=(), thresholds=None):
        super().__init__(thresholds or QualityThresholds())
        self.findings = list(findings)
        self.calls = 0

    def run(self, dataset, analyses):
        self.calls += 1
        return list(self.findings)


class ExplodingCheck(QualityCheck):
    """A check with a bug in it."""

    name = "exploding"
    category = Category.INTEGRITY

    def run(self, dataset, analyses):
        raise RuntimeError("boom")


def finding(message, severity=Severity.INFO, category=Category.MISSING_DATA):
    return QualityFinding(message=message, category=category, severity=severity, check="recording")


def empty_dataset(tmp_path):
    return DatasetInfo(path=tmp_path, files=[])


def test_engine_without_checks_returns_an_empty_report(tmp_path):
    report = QualityEngine(checks=()).evaluate(empty_dataset(tmp_path), [])

    assert report.findings == ()
    assert report.has_findings is False


def test_engine_runs_every_check_once(tmp_path):
    first = RecordingCheck()
    second = RecordingCheck()

    QualityEngine(checks=(first, second)).evaluate(empty_dataset(tmp_path), [])

    assert (first.calls, second.calls) == (1, 1)


def test_engine_collects_findings_from_every_check(tmp_path):
    engine = QualityEngine(
        checks=(RecordingCheck([finding("from a")]), RecordingCheck([finding("from b")]))
    )

    report = engine.evaluate(empty_dataset(tmp_path), [])

    assert sorted(f.message for f in report.findings) == ["from a", "from b"]


def test_engine_orders_findings_most_urgent_first(tmp_path):
    unordered = [
        finding("info", Severity.INFO, Category.METADATA),
        finding("warning", Severity.WARNING, Category.DUPLICATES),
        finding("critical", Severity.CRITICAL, Category.INTEGRITY),
    ]

    report = QualityEngine(checks=(RecordingCheck(unordered),)).evaluate(
        empty_dataset(tmp_path), []
    )

    assert [f.message for f in report.findings] == ["critical", "warning", "info"]


def test_engine_output_does_not_depend_on_the_order_checks_ran(tmp_path):
    findings = [
        finding("info", Severity.INFO, Category.METADATA),
        finding("warning", Severity.WARNING, Category.DUPLICATES),
        finding("critical", Severity.CRITICAL, Category.INTEGRITY),
    ]

    forwards = QualityEngine(checks=(RecordingCheck(findings),)).evaluate(
        empty_dataset(tmp_path), []
    )
    backwards = QualityEngine(checks=(RecordingCheck(reversed(findings)),)).evaluate(
        empty_dataset(tmp_path), []
    )

    assert forwards.findings == backwards.findings


def test_a_crashing_check_becomes_a_critical_internal_finding(tmp_path):
    surviving = RecordingCheck([finding("survived")])

    report = QualityEngine(checks=(ExplodingCheck(QualityThresholds()), surviving)).evaluate(
        empty_dataset(tmp_path), []
    )

    internal = [f for f in report.findings if f.category is Category.INTERNAL]
    assert len(internal) == 1
    assert internal[0].severity is Severity.CRITICAL
    assert internal[0].check == "exploding"
    assert internal[0].message == "quality check 'exploding' failed: RuntimeError: boom"
    assert internal[0].evidence == {"check": "exploding", "error": "RuntimeError"}
    # The other check still ran: one bug must not hide the rest of the report.
    assert any(f.message == "survived" for f in report.findings)


def test_engine_uses_the_default_checks_when_none_are_given():
    engine = QualityEngine()

    assert [check.name for check in engine.checks] == [
        check.name for check in default_checks(engine.thresholds)
    ]
    assert len(engine.checks) == 6


def test_engine_hands_its_thresholds_to_the_default_checks():
    thresholds = QualityThresholds(missing_pct_warning=1.0)

    engine = QualityEngine(thresholds=thresholds)

    assert all(check.thresholds is thresholds for check in engine.checks)


def test_class_balance_runs_only_when_a_label_column_is_named():
    named = [check.name for check in default_checks(QualityThresholds(), "diagnosis")]
    unnamed = [check.name for check in default_checks(QualityThresholds())]

    assert "class_balance" in named
    assert "class_balance" not in unnamed


def test_engine_gives_the_label_column_to_the_balance_check():
    engine = QualityEngine(label_column="diagnosis")

    (balance,) = [check for check in engine.checks if check.name == "class_balance"]
    assert balance.label_column == "diagnosis"


def test_evaluate_runs_the_default_checks(tmp_path):
    report = evaluate(empty_dataset(tmp_path), [])

    assert [f.message for f in report.findings] == ["dataset contains no files"]
