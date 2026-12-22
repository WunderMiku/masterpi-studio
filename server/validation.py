"""AST validator for custom MasterPi Studio Python programs."""

from __future__ import annotations

import ast
from typing import Any, Dict, List


def validate_program_code(code: str) -> Dict[str, Any]:
    """Validate custom program Python syntax and check for setup/step hooks."""
    errors: List[str] = []
    has_setup = False
    has_step = False

    if not isinstance(code, str) or not code.strip():
        return {
            "valid": False,
            "errors": ["Program code cannot be empty."],
            "has_setup": False,
            "has_step": False,
        }

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        line_info = f" (line {exc.lineno})" if exc.lineno else ""
        errors.append(f"SyntaxError{line_info}: {exc.msg}")
        return {
            "valid": False,
            "errors": errors,
            "has_setup": False,
            "has_step": False,
        }

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "setup":
                has_setup = True
            elif node.name == "step":
                has_step = True

    if not has_step:
        errors.append("Program must define a `step(robot, frame, sensors)` function.")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "has_setup": has_setup,
        "has_step": has_step,
    }
