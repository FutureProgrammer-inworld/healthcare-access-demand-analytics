
import ast
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DAG_FILE = PROJECT_ROOT / "dags" / "pipeline_healthcare.py"


def load_dag_ast():
    source = DAG_FILE.read_text(encoding="utf-8")
    return ast.parse(source)


def get_task_ids(tree):
    task_ids = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        if not isinstance(node.func, ast.Name):
            continue

        if node.func.id != "BashOperator":
            continue

        for keyword in node.keywords:
            if keyword.arg == "task_id":
                task_ids.append(ast.literal_eval(keyword.value))

    return task_ids


def get_names(node):
    if isinstance(node, ast.Name):
        return [node.id]

    if isinstance(node, (ast.List, ast.Tuple)):
        names = []
        for element in node.elts:
            names.extend(get_names(element))
        return names

    return []


def get_dependencies(tree):
    dependencies = set()

    for node in ast.walk(tree):
        if not isinstance(node, ast.BinOp):
            continue

        if not isinstance(node.op, ast.RShift):
            continue

        upstream_tasks = get_names(node.left)
        downstream_tasks = get_names(node.right)

        for upstream in upstream_tasks:
            for downstream in downstream_tasks:
                dependencies.add((upstream, downstream))

    return dependencies


def test_dag_file_exists():
    assert DAG_FILE.exists()


def test_dag_id_is_correct():
    tree = load_dag_ast()

    dag_ids = [
        ast.literal_eval(keyword.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "DAG"
        for keyword in node.keywords
        if keyword.arg == "dag_id"
    ]

    assert "pipeline_healthcare" in dag_ids


def test_dag_has_nine_tasks():
    tree = load_dag_ast()

    task_ids = get_task_ids(tree)

    assert len(task_ids) == 9


def test_all_expected_tasks_exist():
    tree = load_dag_ast()

    task_ids = set(get_task_ids(tree))

    expected_tasks = {
    "extract_puskesmas_kabkota",
    "clean_population",
    "validate_puskesmas",
    "validate_population",
    "integrate_datasets",
    "validate_integration",
    "transform_analytics",
    "build_duckdb_warehouse",
    "generate_analytical_insights",
    }

    assert task_ids == expected_tasks


def test_task_dependencies_are_correct():
    tree = load_dag_ast()

    dependencies = get_dependencies(tree)

    expected_dependencies = {
    ("extract_puskesmas", "validate_puskesmas"),
    ("clean_population", "validate_population"),
    ("validate_puskesmas", "integrate_data"),
    ("validate_population", "integrate_data"),
    ("integrate_data", "validate_integration"),
    ("validate_integration", "transform_analytics"),
    ("transform_analytics", "build_warehouse"),
    ("build_warehouse", "generate_analytical_insights"),
    }

    assert dependencies == expected_dependencies

def test_dag_has_retry_configuration():
    tree = load_dag_ast()

    default_args = next(
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name)
            and target.id == "default_args"
            for target in node.targets
        )
    )

    assert isinstance(default_args, ast.Dict)

    config = {
        ast.literal_eval(key): value
        for key, value in zip(
            default_args.keys,
            default_args.values
        )
    }

    assert ast.literal_eval(config["retries"]) == 2

    assert isinstance(
        config["on_failure_callback"],
        ast.Name
    )

    assert (
    config["on_failure_callback"].id
    == "notify_task_failure"
    )


def test_dag_has_monthly_schedule():
    tree = load_dag_ast()

    schedules = [
        ast.literal_eval(keyword.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "DAG"
        for keyword in node.keywords
        if keyword.arg == "schedule"
    ]

    assert "@monthly" in schedules
