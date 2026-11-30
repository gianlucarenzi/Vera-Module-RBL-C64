# Note e differenze note

Cose note che non bloccano la produzione ma vanno tenute presenti. Per ogni voce:
dove si vede, da quando c'è, cosa fare.

Nessuna differenza aperta: `kicadcli pcb check VERA-MODULE-RBL.kicad_pcb VERA-MODULE-RBL.sch`
dà 0 differenze.

## Ferrite L1: 800 mA bastano (risolto il 2026-11-30)

Il PCB riportava ancora il valore del pezzo precedente, `FB0805100R100MHZ4A`
(LCSC C15957, 4 A), mentre schematico, netlist, BOM e CPL usano da tempo
`FB0805100R100MHZ800mA` (LCSC **C1015**, Basic: 100 Ω @ 100 MHz, 150 mΩ, 800 mA, 0805).
La differenza nasce dal commit `62ed0d0` (2026-11-15, "BOM: Basic JLCPCB parts
instead of Extended, two part fixes"), che ha cambiato lo schematico senza
riallineare il PCB. Deciso di tenere C1015 e di allineare il PCB: il valore del testo (layer `B.Fab`) è
stato cambiato in `FB0805100R100MHZ800mA`; footprint e posizione sono gli stessi, quindi
Gerber e CPL non cambiano. La BOM interattiva (`ibom/ibom.html`) è stata rigenerata.

**Perché 800 mA bastano.** L1 è nel foglio `busdecoder.sch` e collega la rete `3V3` alla
rete `/BusDecoder/VDD3P3`, cioè solo ai pin 2 e 3 di U7 (ESP32-S3FN8, dominio
analogico) con C15 e C16. Gli altri pin di alimentazione di U7 e il resto della scheda
sono direttamente sul `3V3`: L1 non porta la corrente della scheda. Datasheet ESP32-S3
v2.2 (`ESP32-S3_Datasheet.pdf`): corrente d'ingresso cumulativa richiesta 0,5 A
(Tab. 5-2); picco dell'intero chip in TX 340 mA in Wi-Fi 802.11b a 21 dBm e 335 mA in
BLE a 21 dBm (Tab. 5-7 e 5-8). Il datasheet non dà la ripartizione per pin, ma il totale
del chip è un limite superiore per L1: 800 mA sono 2,35 volte quel valore, e la caduta
con 150 mΩ è al massimo 51 mV (3,3 V → circa 3,25 V, dentro 3,0–3,6 V).

**Se servisse una ferrite da 4 A.** Su JLCPCB (controllo del 2026-11-30) le uniche ferriti
Basic sono C1015 (0805, 800 mA), C1017 (0805, 500 mA), C14709 (0603, 2 A) e C1002 (0603,
200 mA): nessuna 0805 Basic arriva a 2 A. Tutte le 0805 da 4 A sono Extended; la migliore
è C15957 (TDK MPZ2012S101AT000, 20 mΩ), già nella libreria RetroBitLab come
`FB0805100R100MHZ4A`: basta cambiare il simbolo di L1 e rifare `./check_jlcpcb_stock.sh`.
