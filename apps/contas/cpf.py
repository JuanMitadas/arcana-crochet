"""CPF (Brazilian taxpayer number) checks."""


def limpar(cpf: str) -> str:
    return "".join(c for c in (cpf or "") if c.isdigit())


def valido(cpf: str) -> bool:
    """11 digits with both check digits right (and not all the same digit)."""
    numeros = limpar(cpf)
    if len(numeros) != 11 or numeros == numeros[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(int(numeros[i]) * (tamanho + 1 - i) for i in range(tamanho))
        digito = (soma * 10) % 11 % 10
        if digito != int(numeros[tamanho]):
            return False
    return True


def formatar(cpf: str) -> str:
    n = limpar(cpf)
    return f"{n[:3]}.{n[3:6]}.{n[6:9]}-{n[9:]}" if len(n) == 11 else cpf or ""
