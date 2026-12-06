# Twi Corpus Explorer

An interactive corpus linguistics tool for **Twi (Akan)**, built around two openly licensed, verse-aligned Bible translations: **Asante Twi** and **Akuapem Twi** (approximately 690,000 words each).

The tool brings standard corpus methods together: concordance searches, frequency analysis, n-grams, collocations and part-of-speech tagging. It also includes a dialect-comparison feature that identifies Asante–Akuapem correspondences in the aligned texts.

This project began as corpus linguistics coursework and was extended into a more substantial tool for exploring linguistic data. Akan is the case study because I have native-speaker knowledge and the language remains comparatively under-resourced in computational research. The corpus methods and data-processing skills are relevant to other languages and text collections too.

## Features

| Feature | Description |
|---|---|
| Corpus overview | Tokens, types, type-token ratio (TTR), standardised TTR, hapaxes and per-book statistics |
| Passage reader | Read passages using Twi or English book names and chapter/verse references |
| Search and concordance | Search for words, regular expressions or POS tags, with verse references |
| Frequencies and n-grams | Examine frequency distributions and n-grams across the corpus or around a selected word |
| Collocations | Calculate PMI, t-score and Dice association scores |
| POS tagging | Tag passages using Universal Dependencies tags and a perceptron tagger |
| Dialect comparison | Compare parallel passages, identify keyness and look up words across dialects |
| Scope and stopwords | Limit analyses to the whole Bible, Old Testament, New Testament or chosen books; turn stopword removal on or off |
| Export | Export corpus data as TSV, including references, segmented tokens and stopword-filtered text |

## Quick start

```bash
pip install -r requirements.txt

# First run downloads both Bible translations (~8 MB) and opens the menu
python akan_bible.py

# Start with Akuapem Twi
python akan_bible.py --dialect akuapem
```

Every result is also saved to `data/results/`.

## Example: dialect correspondences identified in the data

The following examples were identified through keyness analysis (Dunning log-likelihood) across the full Bible corpus, without supplying dialect-specific correspondence rules to the tool.

| Asante Twi | Akuapem Twi | Note |
|---|---|---|
| sɛ | se | Complementizer “that” |
| deɛ | nea | Relative “what, that which” |
| ɛberɛ | bere | “Time” |
| sɛdeɛ | sɛnea | “As, how” |
| enti | nti | “Therefore” |
| firi / firii | fi / fii | “Come from” |
| Israelfoɔ | Israelfo | Final *-ɔ* in the Asante plural suffix *-foɔ* |
| nsuo | nsu | “Water”; found by word lookup, with 89% of matching verses compared with 1.7% overall |

These are patterns in the selected translations and corpus, not necessarily exhaustive descriptions of either dialect.

## Design and implementation notes

- **Verse alignment:** Both editions use shared book/chapter/verse keys, allowing each Asante verse to be paired with its Akuapem counterpart.
- **ɛ/ɔ-insensitive matching:** Stopword and book-name matching folds `ɛ` to `e` and `ɔ` to `o`. For example, `se` in a stopword list also matches `sɛ`.
- **N-gram boundaries:** N-grams do not cross removed stopwords or verse boundaries, preventing stopword removal from creating artificial bigrams.
- **Vocabulary statistics:** Standardised TTR (mean TTR over 1,000-word chunks) is reported alongside plain TTR, because plain TTR decreases as corpus size grows.
- **POS tagging:** The included `twi_pos_model.pkl` is a perceptron tagger trained in an earlier Akan corpus project. It tags each verse in context.

## Data and licence

Code: [MIT](LICENSE).

The Bible texts are *Biblica® Wɔnhia ɛho kwamma nwoma Asante Twi Nkwa Asɛm* and *Biblica® Wonhia ɛho kwamma nhoma Akuapem Twi Nkwa Asɛm*, © 1996, 2020 Biblica, Inc., licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), and obtained from [eBible.org](https://ebible.org/).

Derived files (for example, stopword-filtered text) are modified versions and must be shared under CC BY-SA 4.0. They must not use the Biblica® trademark in their titles. Each export folder includes an `ATTRIBUTION.txt`.

The Bible text is downloaded at runtime and is not stored in this repository.

## Development and attribution

I wrote the original tool for corpus linguistics coursework and directed its extension into the current version, including the corpus questions, the Akan-specific language decisions and the linguistic analysis. For the extension, Claude Code was used to write a substantial amount of the code, debug it and set up the environment.
