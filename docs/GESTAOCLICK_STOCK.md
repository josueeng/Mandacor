# Consulta automática de estoque GestãoClick

## Fluxo

Depois de uma nova leitura na busca por espectro, o MANDACOR consulta automaticamente o produto referente à fórmula candidata mais próxima; abrir qualquer outra fórmula consulta novamente aquela fórmula. O operador escolhe uma vez a loja em Configurações (Araripina ou Simões), persistida no dispositivo. A consulta é de leitura, não registra venda, baixa estoque nem altera a fórmula SkyMix.

Os IDs das lojas reais são configurados privadamente no servidor. A API valida o nome da loja retornada pelo GestãoClick antes de consultar estoque; filiais de teste e divergências são recusadas.

A classificação é feita por código de fórmula quando coincidente e por nome completo da cor + sistema de tinta, preservando variantes (ex.: Prata Bari x Prata Bari II), e rejeitando divergência explícita de acabamento ou montadora. O código pronto de varejo pode não coincidir com o código da fórmula manipulada. `MANI`, `MANIP` ou `MANIPULADO` identifica cadastro de preparo; nunca é declarado como lata pronta, mesmo que informe estoque positivo. A quantidade da lata é identificada no nome do SKU; não presumir que estoque fracionário representa uma embalagem disponível. Resultado parcial, credencial ausente, falha de rede, produto com variação ou estoque desconhecido exige conferência. Uma coincidência de cadastro não prova identidade espectral: conferir a chapinha.

## Configuração no computador do MANDACOR

A integração existente no aplicativo Floot tem credenciais isoladas do projeto. Configure uma chave exclusiva de **consulta de produtos e estoque** do GestãoClick no servidor local MANDACOR, com acesso autorizado às duas lojas reais. Não use a chave de vendas. O backend lê as variáveis de ambiente `GESTAOCLICK_ACCESS_TOKEN`, `GESTAOCLICK_SECRET_ACCESS_TOKEN`, `GESTAOCLICK_ARARIPINA_SHOP_ID` e `GESTAOCLICK_SIMOES_SHOP_ID`; não coloque valores no repositório, no app, nem no chat. Configure-as no ambiente do Windows que inicia o backend (ou serviço do servidor) e reinicie o MANDACOR. A aplicação móvel não precisa receber as chaves.

Rota: `GET /api/v1/formulas/{product_code}/availability?shop_id=ARARIPINA`. A consulta via HTTPS utiliza a API de produtos com `codigo` e `nome`, paginação limitada, loja explícita e sem cache. As respostas contêm somente dados mínimos de produto, sem segredos, custos ou dados de clientes. Use o backend local numa rede confiável, conforme a configuração existente do MANDACOR.

A consulta continuará a mostrar estado indisponível até a credencial ser configurada e testada com uma leitura real em cada loja. Não há conexão direta para abrir uma fórmula na interface SkyMix nesta alteração; os códigos da fórmula e universal permanecem visíveis.
