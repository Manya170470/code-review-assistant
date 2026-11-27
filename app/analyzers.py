"""Static analysis rules: regex rules on lines + AST rules on full files."""
import ast
import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .schemas import Finding

SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


@dataclass
class SourceFile:
    path: str
    lines: List[Tuple[int, str]]          # (line number in new file, text) - only lines to review
    source: Optional[str] = None           # full file text, when available (enables AST rules)


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: "re.Pattern[str]"
    severity: str
    category: str
    message: str
    skip_comments: bool = True


RULES: List[Rule] = [
    Rule("BARE_EXCEPT", re.compile(r"^\s*except\s*:"), "high", "bug",
         "Bare `except:` swallows every error (including KeyboardInterrupt). Catch specific exceptions."),
    Rule("EVAL_EXEC", re.compile(r"(?<![\w.])(eval|exec)\("), "high", "security",
         "`eval`/`exec` can run arbitrary code. Use `ast.literal_eval` or a safer design."),
    Rule("SHELL_TRUE", re.compile(r"shell\s*=\s*True"), "high", "security",
         "`shell=True` risks command injection. Pass an argument list instead."),
    Rule("HARDCODED_SECRET",
         re.compile(r"""(?i)\b(password|passwd|secret|api_?key|token)\w*\s*=\s*["'][^"']{4,}["']"""),
         "high", "security", "Possible hard-coded credential. Load secrets from the environment or a vault."),
    Rule("SQL_INJECTION",
         re.compile(r"""\.execute\(\s*(?:f["']|["'][^"']*["']\s*(?:%|\+)|["'][^"']*["']\.format\()"""),
         "high", "security", "SQL built with string formatting. Use parameterised queries."),
    Rule("YAML_UNSAFE_LOAD", re.compile(r"yaml\.load\((?![^)]*Loader)"), "medium", "security",
         "`yaml.load` without a Loader can execute arbitrary objects. Use `yaml.safe_load`."),
    Rule("MUTABLE_DEFAULT", re.compile(r"def\s+\w+\(.*=\s*(\[\]|\{\}|set\(\)|dict\(\)|list\(\))"),
         "medium", "bug", "Mutable default argument is shared between calls. Default to `None` instead."),
    Rule("EQ_NONE", re.compile(r"[=!]=\s*None\b"), "low", "bug",
         "Compare to `None` with `is` / `is not`."),
    Rule("PRINT_DEBUG", re.compile(r"^\s*print\("), "low", "style",
         "`print` left in code. Use the `logging` module."),
    Rule("TODO_COMMENT", re.compile(r"#\s*(TODO|FIXME|XXX)\b"), "low", "maintainability",
         "Unresolved TODO/FIXME. Track it in an issue.", skip_comments=False),
    Rule("LONG_LINE", re.compile(r"^.{121,}$"), "low", "style", "Line is longer than 120 characters."),
]


def run_regex_rules(f: SourceFile) -> List[Finding]:
    findings: List[Finding] = []
    for lineno, text in f.lines:
        is_comment = text.lstrip().startswith("#")
        for rule in RULES:
            if rule.skip_comments and is_comment:
                continue
            if rule.pattern.search(text):
                findings.append(Finding(file=f.path, line=lineno, rule=rule.id,
                                        severity=rule.severity, category=rule.category,
                                        message=rule.message))
    return findings


def run_ast_rules(path: str, source: str) -> List[Finding]:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [Finding(file=path, line=exc.lineno or 1, rule="SYNTAX_ERROR", severity="high",
                        category="bug", message=f"File does not parse: {exc.msg}.")]
    findings: List[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        length = (node.end_lineno or node.lineno) - node.lineno + 1
        n_args = len(node.args.args) + len(node.args.kwonlyargs)
        if length > 50:
            findings.append(Finding(file=path, line=node.lineno, rule="FUNCTION_TOO_LONG",
                                    severity="medium", category="maintainability",
                                    message=f"`{node.name}` is {length} lines long. Consider splitting it."))
        if n_args > 6:
            findings.append(Finding(file=path, line=node.lineno, rule="TOO_MANY_ARGS",
                                    severity="low", category="maintainability",
                                    message=f"`{node.name}` takes {n_args} arguments. Group them in an object."))
        if not node.name.startswith("_") and ast.get_docstring(node) is None:
            findings.append(Finding(file=path, line=node.lineno, rule="MISSING_DOCSTRING",
                                    severity="low", category="style",
                                    message=f"Public function `{node.name}` has no docstring."))
    return findings


def analyze_file(f: SourceFile) -> List[Finding]:
    findings = run_regex_rules(f)
    if f.source:
        findings += run_ast_rules(f.path, f.source)
    return findings


def parse_unified_diff(diff: str) -> List[SourceFile]:
    """Extract added lines (with new-file line numbers) of .py files from a unified diff."""
    files: List[SourceFile] = []
    current: Optional[SourceFile] = None
    new_line = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            path = path[2:] if path.startswith("b/") else path
            current = SourceFile(path=path, lines=[]) if path.endswith(".py") else None
            if current:
                files.append(current)
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            new_line = int(m.group(1)) if m else 1
        elif current is None or raw.startswith("---") or raw.startswith("\\"):
            continue
        elif raw.startswith("+"):
            current.lines.append((new_line, raw[1:]))
            new_line += 1
        elif raw.startswith("-"):
            continue
        else:                                   # context line
            new_line += 1
    return [f for f in files if f.lines]
