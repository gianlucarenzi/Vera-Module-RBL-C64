# Note e differenze note

Cose note che non bloccano la produzione ma vanno tenute presenti. Per ogni voce:
dove si vede, da quando c'è, cosa fare.

## Ferrite L1: valore diverso tra schematico e PCB

Stato al 2026-11-30. Il controllo
`kicadcli pcb check VERA-MODULE-RBL.kicad_pcb VERA-MODULE-RBL.sch` (presenza dei
componenti, footprint, valori e collegamenti) trova **solo** questa differenza.

| | Schematico, netlist, BOM e CPL (quello che si ordina) | PCB (`VERA-MODULE-RBL.kicad_pcb`) |
|---|---|---|
| Valore | `FB0805100R100MHZ800mA` | `FB0805100R100MHZ4A` |
| Parte | LCSC **C1015**, Basic: 100 Ω @ 100 MHz, 150 mΩ, **800 mA**, 0805 | il pezzo precedente, LCSC C15957: 100 Ω @ 100 MHz, 20 mΩ, **4 A**, 0805 |
| Footprint | `Inductor_SMD:L_0805_2012Metric_Pad1.15x1.40mm_HandSolder` | lo stesso |

**Dove.** L1 è nel foglio `busdecoder.sch`: collega la rete `3V3` alla rete
`/BusDecoder/VDD3P3`, cioè ai pin 2 e 3 di U7 (ESP32-S3FN8), con C15 e C16.

**Origine.** Il commit `62ed0d0` (2026-11-15, "BOM: Basic JLCPCB parts instead of
Extended, two part fixes") ha sostituito nello schematico la ferrite da 4 A (C15957)
con quella da 800 mA (C1015, Basic) e la netlist è stata rigenerata. Il PCB non è
stato riallineato alla netlist: il footprint è lo stesso e il valore è solo un testo,
quindi nel PCB è rimasto il vecchio.

**Effetti.**

- L'ordine JLCPCB (BOM e CPL) usa C1015, 800 mA: la BOM nasce dallo schematico.
- Gerber e CPL non cambiano: stesso footprint, stessa posizione. Il testo del valore
  è sul layer `B.Fab`, che non è nella serigrafia.
- La BOM interattiva (`ibom/ibom.html`) è generata dal PCB, senza file di netlist
  (vedi `ibom.config.ini`), e quindi mostra il valore del PCB, `FB0805100R100MHZ4A`.

**Da decidere.**

1. Se 800 mA bastano per L1. Cambiano la resistenza, 150 mΩ invece di 20 mΩ, e il
   limite di corrente, 800 mA invece di 4 A; a 0,5 A, per esempio, cadono 75 mV invece
   di 10 mV. Il carico è il picco di assorbimento dei pin VDD3P3 di U7 (datasheet in
   `ESP32-S3_Datasheet.pdf`) più C15 e C16.
2. Poi allineare i due lati:
   - si tiene C1015: aggiornare il valore nel PCB (Pcbnew, Strumenti → Carica netlist,
     come al punto 6 del `WORKFLOW.md`), salvare e rilanciare `./output_job.sh <versione>`;
   - si torna a C15957 (4 A): cambiare il simbolo di L1 nello schematico
     (`FB0805100R100MHZ4A` nella libreria `RetroBitLab`), rifare
     `./check_jlcpcb_stock.sh` e rigenerare.

Uscita del controllo:

```
L1: value sch 'FB0805100R100MHZ800mA' / pcb 'FB0805100R100MHZ4A'
1 difference(s)
```
