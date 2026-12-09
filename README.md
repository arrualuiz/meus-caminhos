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
xdg-open saida/relatorio.html
```

Na primeira análise, abro o `dados/lugares.json` e troco "Lugar 1", "Lugar 2"… por nomes de verdade. A próxima análise já usa os nomes.

## Como funciona

1. **Ler e limpar** (`caminhos/ler.py`): junta todos os CSV e GPX, tira ponto com precisão pior que 35 m e salto impossível (mais de 200 km/h).
2. **Viagens** (`caminhos/viagens.py`): corta onde passou 5 min sem ponto ou fiquei 5 min parado num raio de 50 m (moto estacionada). Viagem com menos de 500 m ou 2 min é descartada.
3. **Paradas**: abaixo de 5 km/h é parado. Parada de 8 s ou mais conta. Paro, ando uns metros na fila e paro de novo = uma parada só.
4. **Sinaleiros** (`caminhos/semaforos.py`): baixa do OpenStreetMap (Overpass) os sinaleiros da região uma vez só e guarda em `dados/cache/`. Junta os nós do mesmo cruzamento e dá nome pelas ruas ("Rua A × Rua B"). Parada que termina a até 45 m de um sinaleiro é parada de sinaleiro; as outras são trânsito.
5. **Lugares e versões** (`caminhos/versoes.py`): começo e fim de cada viagem viram lugares (raio de 300 m). Cada trajeto (origem → destino, ida e volta separadas) é dividido em versões: o caminho vira um conjunto de quadradinhos de 60 m, e viagens com 70% ou mais em comum são a mesma versão.
6. **Análise** (`caminhos/analise.py`): para cada versão, mediana, melhor e pior tempo, tempo no sinaleiro, sinaleiros que só ela tem e tempo por horário de saída. Só comparo versões com 2 viagens ou mais.
7. **Relatório** (`caminhos/relatorio.py`): um HTML só, com mapa, a comparação das versões, o ranking dos sinaleiros e todas as viagens.

## Os trajetos de exemplo

`caminhos/exemplo.py` inventa uma cidade em grade com 20 viagens Casa ↔ Trabalho: a versão A passa por sinaleiros rápidos e a B por lentos. Ele grava junto um `gabarito.json`, e os testes conferem se a análise acha as 20 viagens, separa as versões certas, conta as paradas e recomenda a A. O relatório de exemplo avisa no topo que os dados são inventados.

## Privacidade

Esse é o dado mais sensível que eu tenho: onde moro, onde trabalho, a que horas saio. Por isso:

- `dados/` e `saida/` ficam fora do git (`.gitignore`);
- a única coisa que sai do PC é o pedido dos sinaleiros ao OpenStreetMap, que manda só um retângulo da região (não os trajetos), e uma vez só por causa do cache. Com `--sem-internet` nem isso.

## Onde parei

- **09/12/2026:** fase 1 pronta e testada com os trajetos de exemplo (12 testes passando; download dos sinaleiros testado num pedaço do centro de Curitiba). Falta gravar trajetos de verdade.

## Próximos passos

- Gravar 2 semanas de trajetos e rodar a primeira análise de verdade.
- Ajustar os limites (5 km/h, 8 s, 45 m) com os dados reais da moto: no corredor entre os carros as paradas são mais curtas.
- Ver se vale separar o tempo do sinaleiro em "fila" e "no vermelho".
- Decidir a fase 2 (app próprio) só depois de ver o primeiro relatório.
