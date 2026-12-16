import ast
import operator

OPERACIONES = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def calcular(expresion: str) -> str:
    """Calcula una cuenta con + - * / sin ejecutar código."""

    def evaluar(nodo):
        if isinstance(nodo, ast.Constant) and type(nodo.value) in (int, float):
            return nodo.value
        if isinstance(nodo, ast.BinOp) and type(nodo.op) in OPERACIONES:
            return OPERACIONES[type(nodo.op)](evaluar(nodo.left), evaluar(nodo.right))
        if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, ast.USub):
            return -evaluar(nodo.operand)
        raise ValueError("Operación no permitida")

    arbol = ast.parse(expresion, mode="eval")
    return str(evaluar(arbol.body))


DEFINICION_CALCULAR = {
    "name": "calcular",
    "description": (
        "Hace cuentas exactas, como presupuestos o reparto de gastos de un viaje. "
        "Úsala siempre que haya que calcular. "
        "Solo admite números, paréntesis y las operaciones + - * /."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "expresion": {
                "type": "string",
                "description": "La cuenta, por ejemplo: (120 + 45) * 2",
            }
        },
        "required": ["expresion"],
    },
}
