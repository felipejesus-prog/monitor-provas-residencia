# Monitor de provas de residência médica

O GitHub Actions consulta páginas oficiais às segundas-feiras, por volta de 3h17 de Brasília. As consultas respeitam as restrições de acesso. Os links descobertos em cada seleção também ajudam a encontrar cadernos e processos novos nos portais das organizadoras.

[Fontes monitoradas](fontes.json) · [Fila acumulada](fila.json) · [Última busca por fonte](ultima-busca.json) · [Histórico das execuções](../../actions/workflows/buscar.yml)

Cada registro tem número sequencial, fonte, página de origem, endereço público, tipo de indício e data. A fila preserva os registros antigos mesmo quando uma página sai do ar. Um link identificado como possível gabarito definitivo precisa ser aberto e conferido com o caderno e com as retificações da banca. Falhas de acesso, páginas dinâmicas e páginas sem links identificados ficam registradas para conferência.

O repositório guarda apenas o monitor, seus testes e metadados de endereços públicos. A correção das questões acontece em outra etapa.
