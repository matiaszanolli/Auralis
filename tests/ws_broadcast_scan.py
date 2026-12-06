"""How the WS contract tests read a ``broadcast_typed(...)`` call's discriminator.

Three tests scan the backend AST for typed broadcasts (#5293's literal-discriminator
rule, #4680's registry drift check and the frontend registry contract). They share
this reading so an emitter shape one of them accepts cannot be invisible to another:
``PlaybackService.play`` announces ``"playback_resumed" if resumed else
"playback_started"`` (#6725), and a scanner that saw only plain constants reported
both types as never emitted.
"""

import ast


def is_broadcast_typed(node: ast.AST) -> bool:
    """True for a direct ``broadcast_typed(...)`` call."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "broadcast_typed"
    )


def literal_values(node: ast.expr) -> list[object] | None:
    """The literal(s) an expression can take: a constant, or an ``a if c else b``
    of literals. None when any branch is not a literal."""
    if isinstance(node, ast.Constant):
        return [node.value]
    if isinstance(node, ast.IfExp):
        body, orelse = literal_values(node.body), literal_values(node.orelse)
        return body + orelse if body is not None and orelse is not None else None
    return None


def discriminators(call: ast.Call) -> list[str] | None:
    """The message types a ``broadcast_typed`` call can send, or None when its
    discriminator is missing or not made of string literals."""
    values = literal_values(call.args[1]) if len(call.args) >= 2 else None
    if values is None or not all(isinstance(v, str) for v in values):
        return None
    return [str(v) for v in values]
