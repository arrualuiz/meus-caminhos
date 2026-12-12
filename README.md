# Meus caminhos de moto

Gravo o GPS do celular em cada trajeto de moto e um script em Python, no PC, me diz:

- **quanto tempo fico em cada sinaleiro** (e quais são os que mais me seguram);
- **quais versões** do mesmo trajeto eu faço (por exemplo, Casa → Trabalho pela avenida ou pelas ruas de dentro);
- **qual versão é a melhor**, no geral e por horário de saída.

Tudo roda no meu PC e os dados de localização não vão para o git.

## Comece por aqui

| O quê | Onde |
|---|---|
| Rodar a análise | `python3 meus_caminhos.py analisar` |
| Ver como fica com trajetos inventados | `python3 meus_caminhos.py exemplo` → `saida/exemplo/relatorio.html` |
| Testes | `python3 -m unittest discover -s testes -t .` |
| Onde ponho as gravações do celular | `dados/brutos/` (qualquer subpasta, `.csv` ou `.gpx`) |
| Nome dos lugares (Casa, Trabalho…) | `dados/lugares.json`, criado na primeira análise |
| O relatório | `saida/relatorio.html` |
| Abrir as páginas (o mapa só funciona assim) | `python3 meus_caminhos.py abrir` → http://localhost:8765/site.html |
| Trânsito ao vivo (TomTom): guardar a chave e testar | `python3 meus_caminhos.py chave`, depois `chegada` |
| **No celular, com senha** (a mesma da página do financeiro) | https://minha-moto-la.vercel.app; atualizar: `python3 meus_caminhos.py analisar` e `publicar` |
| Radar que a prefeitura não lista | `dados/radares_extras.json` (`rua`, `onde`, `lat`, `lon`, `limite`) |
| Radar da lista que não existe mais | `dados/radares_ignorados.json` (`lat`, `lon`, `motivo`) |
| Sinaleiro que o mapa não tem | `dados/sinaleiros_extras.json` (`nome`, `lat`, `lon`) |
| A página da moto (chuva, gasolina, km) | `python3 meus_caminhos.py site` → `saida/site.html` |
| Anotar que abasteci | `python3 meus_caminhos.py abastecer 53,54 --km 105700` (`--parcial` se não encheu) |
| Anotar o hodômetro | `python3 meus_caminhos.py km 105700` |

Só usa a biblioteca padrão do Python 3.10+. O mapa do relatório precisa de internet (Leaflet e OpenStreetMap); as tabelas, não.

## As fases

1. **Agora: sem app próprio.** Um app de gravar GPS no celular + este script no PC. Quero 2 semanas de trajetos antes de tirar conclusões.
2. **Depois, se a fase 1 provar que vale:** um app meu (Android em Kotlin, ou um atalho no iPhone) que grava sozinho quando a moto sai e me avisa no caminho.
3. **Por último:** um ESP32 com módulo GPS (NEO-6M) preso na moto, ligado na bateria dela, para não depender do celular.

## Gravar no celular

O ideal é **um ponto a cada 2 ou 3 segundos**. Com 5 s ainda funciona, mas perde algumas paradas curtas (medido com os trajetos de exemplo: com 2 a 3 s acerta quase todas, com 5 s perde umas 8%).

Os nomes dos menus podem estar um pouco diferentes conforme a versão do app.

### iPhone

- **Open GPX Tracker** (grátis, código aberto) ou **myTracks** (tem versão grátis). Os dois gravam com a tela apagada e exportam GPX.
- Em Ajustes → Privacidade → Serviços de Localização → o app: **Sempre** e **Localização Precisa** ligada.
- Começo a gravar antes de sair e paro quando chego. Exporto o GPX pelo botão de compartilhar.

### Android

- **GPSLogger** (de mendhak, grátis, código aberto, no F-Droid e na Play Store).
- Configurações: registrar em **CSV** (pode GPX junto), novo arquivo **uma vez por dia**, intervalo de **2 s**, distância 0, precisão máxima 20 m, só **GPS** (sem rede).
- Tirar o GPSLogger da economia de bateria do Android, senão ele para no meio.
- Pode deixar gravando o dia inteiro: o script corta as viagens sozinho (5 min sem ponto ou 5 min parado no mesmo lugar = fim da viagem).

### Levar os arquivos para o PC

O jeito mais simples é o **LocalSend** (iPhone, Android e Linux, pela rede de casa, sem nuvem): mando do celular e salvo em `~/dev/projetos/meus-caminhos/dados/brutos/`. Por cabo também serve.

Depois:

```bash
cd ~/dev/projetos/meus-caminhos
python3 meus_caminhos.py analisar
python3 meus_caminhos.py abrir
```

Na primeira análise, abro o `dados/lugares.json` e troco "Lugar 1", "Lugar 2"… por nomes de verdade. A próxima análise já usa os nomes.

## Como funciona

1. **Ler e limpar** (`caminhos/ler.py`): junta todos os CSV e GPX, tira ponto com precisão pior que 35 m e salto impossível (mais de 200 km/h).
2. **Viagens** (`caminhos/viagens.py`): corta onde passou 5 min sem ponto ou fiquei 5 min parado num raio de 50 m (moto estacionada). Viagem com menos de 500 m ou 2 min é descartada.
3. **Paradas**: abaixo de 5 km/h é parado. Parada de 8 s ou mais conta. Paro, ando uns metros na fila e paro de novo = uma parada só.
4. **Sinaleiros** (`caminhos/semaforos.py`): baixa do OpenStreetMap (Overpass) os sinaleiros da região uma vez só e guarda em `dados/cache/`. Junta os nós do mesmo cruzamento e dá nome pelas ruas ("Rua A × Rua B"). Parada que termina a até 45 m de um sinaleiro é parada de sinaleiro; as outras são trânsito.
5. **Lugares e versões** (`caminhos/versoes.py`): começo e fim de cada viagem viram lugares (raio de 300 m). Cada trajeto (origem → destino, ida e volta separadas) é dividido em versões: o caminho vira um conjunto de quadradinhos de 60 m, e viagens com 70% ou mais em comum são a mesma versão.
6. **Análise** (`caminhos/analise.py`): para cada versão, mediana, melhor e pior tempo, tempo no sinaleiro, sinaleiros que só ela tem e tempo por horário de saída. Só comparo versões com 2 viagens ou mais.
7. **Pilotagem** (`caminhos/pilotagem.py`): baixa do OpenStreetMap, uma vez, os limites de velocidade das ruas e os radares (`dados/cache/vias_*.json`). Cada ponto do GPS (andando a 15 km/h ou mais) é casado com a rua mais perto na mesma direção; com duas ruas coladas, como a Linha Verde e a marginal, vale a de limite maior. Os radares vêm da lista oficial da prefeitura (transito.curitiba.pr.gov.br/fiscalizacaoeletronica, com coordenadas; o mapa do OpenStreetMap tinha radar que não existe); radar só conta se eu estava na rua dele. "Reduzi pro verde": num sinaleiro em que não parei, vinha a 30 km/h ou mais, baixei para menos de 20 e segui reto.
8. **Relatório** (`caminhos/relatorio.py`): um HTML só, com mapa, a comparação das versões, o ranking dos sinaleiros e todas as viagens.

## A página da moto

- **Chuva:** os pontos, os horários e a regra da capa vêm do `quem-acerta-o-tempo`; o navegador busca a previsão na hora. O estudo da previsão continua lá.
- **Gasolina:** `dados/moto/abastecimentos.csv` (a aba GASOLINA da planilha, abr a nov/2025, mais o que eu anoto) e, só para leitura, o banco do financeiro (as linhas "Completar Tanque da Moto") e as notas fiscais (preço do litro).
- **Consumo:** de tanque cheio a tanque cheio, pela mediana: 47,6 km/l em 2025.
- **Km:** sem hodômetro anotado, estimo pela gasolina (≈). Anotar o hodômetro ao abastecer deixa tudo exato.
- **Chutes a conferir** em `dados/moto/config.json`: tanque de 12 litros, passagem de ônibus, consumo do carro e o preço do litro antes da primeira nota.

## Os trajetos de exemplo

`caminhos/exemplo.py` inventa uma cidade em grade com 20 viagens Casa ↔ Trabalho: a versão A passa por sinaleiros rápidos e a B por lentos. Ele grava junto um `gabarito.json`, e os testes conferem se a análise acha as 20 viagens, separa as versões certas, conta as paradas e recomenda a A. O relatório de exemplo avisa no topo que os dados são inventados.

## Privacidade

Esse é o dado mais sensível que eu tenho: onde moro, onde trabalho, a que horas saio. Por isso:

- `dados/` e `saida/` ficam fora do git (`.gitignore`);
- a página da moto consulta no Open-Meteo a previsão de dois pontos (perto de casa e do trabalho);
- o trânsito ao vivo manda à TomTom pontos a uns 500 m de casa e do trabalho; a chave fica em `~/.config/meus-caminhos/`, fora do git e da página;
- na Vercel, a página e o relatório vão criptografados com a senha (`caminhos/publicar.py`); a chave da TomTom, os pontos a 500 m e o segredo do trânsito ficam em variáveis protegidas do projeto lá;
- no mais, a única coisa que sai do PC são os pedidos dos sinaleiros e dos limites de velocidade ao OpenStreetMap, que mandam só um retângulo da região (não os trajetos), e uma vez só por causa do cache. Com `--sem-internet` nem isso.

## Onde parei

- **09/12/2026:** fase 1 pronta e testada com os trajetos de exemplo (12 testes passando; download dos sinaleiros testado num pedaço do centro de Curitiba). Falta gravar trajetos de verdade.
- **10/12/2026:** 3 viagens reais gravadas (volta de 09/12, ida e volta de 10/12) e analisadas com os sinaleiros do OpenStreetMap. Continuo gravando até ~23/12 para ter 2 semanas de dados. À noite, a página da moto no PC e na Vercel, com a chuva e o trânsito ao vivo. Os números da gasolina e os trajetos só mudam quando eu publico. Falta a leitura de hoje do hodômetro.
- **11/12/2026:** 5 viagens (ida pela Brigadeiro Franco e volta pela 24 de Maio). Sinaleiro da Saldanha × Visconde de Nacar cadastrado à mão; o "Como eu piloto" (limites, radares, reduzidas pro verde) entrou no relatório. Radar da Westphalen do Parolin cadastrado onde eu sei que ele está; o radar que o mapa põe no nº 2833 não existe (conferido), ficou em `radares_ignorados.json`.

## Próximos passos

- Gravar 2 semanas de trajetos e rodar a primeira análise de verdade.
- Ajustar os limites (5 km/h, 8 s, 45 m) com os dados reais da moto: no corredor entre os carros as paradas são mais curtas.
- Ver se vale separar o tempo do sinaleiro em "fila" e "no vermelho".
- Decidir a fase 2 (app próprio) só depois de ver o primeiro relatório.
