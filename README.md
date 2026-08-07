# CRCasa Calculadora de Equivalência de Pneus — versão auditada 1.1

## Escopo

Esta versão contém a base **agrícola**. Medidas OTR e industriais ainda não fazem parte da base validada e devem ser incorporadas em um módulo separado.

## Arquivos obrigatórios

- `app.py`
- `base_medidas.csv`
- `requirements.txt`

Mantenha os três arquivos na raiz do mesmo repositório.

## Teste antes de publicar

```bash
pip install -r requirements.txt
python validar_projeto.py
streamlit run app.py
```

O validador precisa terminar com `RESULTADO: APROVADO`.

## Publicação no Streamlit Community Cloud

Selecione o repositório correto e informe `app.py` como arquivo principal. Após cada alteração na base, execute novamente `python validar_projeto.py` antes do commit.

## Limite técnico

O aplicativo compara diâmetro externo e identifica a qualidade da fonte. O resultado não constitui homologação automática. A substituição final exige validação de aro, capacidade de carga, pressão, largura, espaço físico, aplicação e catálogo do fabricante.
