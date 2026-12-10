# Hyphen repairs

Repairs of hyphen-broken words in `vienna-1969/units.jsonl`,
performed by `tools/join_hyphen_breaks.py`. Each repair merges
two consecutive lines of a unit into one, joining the broken
parts of the word and dropping the first token of the second line.

| article | broken form | united form | source |
| --- | --- | --- | --- |
| 13 | `ex / changed` | `exchanged` | vienna-1969.pdf, page 6 |
| 13 | `in / struments` | `instruments` | vienna-1969.pdf, page 3 |
| 14 | `ratifica / tion` | `ratification` | vienna-1969.pdf, page 2 |
| 15 | `con / sent` | `consent` | vienna-1969.pdf, page 2 |
| 17 | `be / tween` | `between` | vienna-1969.pdf, page 3 |
| 17 | `provi / sions` | `provisions` | vienna-1969.pdf, page 3 |
| 18 | `pur / pose` | `purpose` | vienna-1969.pdf, page 4 |
| 18 | `in / tention` | `intention` | vienna-1969.pdf, page 4 |
| 19 | `incom / patible` | `incompatible` | vienna-1969.pdf, page 9 |
| 2 | `instru / ment` | `instrument` | vienna-1969.pdf, page 2 |
| 20 | `subse / quent` | `subsequent` | vienna-1969.pdf, page 4 |
| 20 | `be / tween` | `between` | vienna-1969.pdf, page 3 |
| 20 | `compe / tent` | `competent` | vienna-1969.pdf, page 3 |
| 20 | `reserv / ing` | `reserving` | vienna-1969.pdf, page 7 |
| 20 | `ac / cepted` | `accepted` | vienna-1969.pdf, page 7 |
| 20 | `pro / vides,` | `provides` | vienna-1969.pdf, page 5 |
| 21 | `provi / sions` | `provisions` | vienna-1969.pdf, page 3 |
| 21 | `reserva / tion;` | `reservation` | vienna-1969.pdf, page 3 |
| 21 | `reser / vation` | `reservation` | vienna-1969.pdf, page 3 |
| 22 | `con / tracting` | `contracting` | vienna-1969.pdf, page 3 |
| 23 | `ex / pressing` | `expressing` | vienna-1969.pdf, page 3 |
| 24 | `pro / vide` | `provide` | vienna-1969.pdf, page 5 |
| 25 | `other / wise` | `otherwise` | vienna-1969.pdf, page 5 |
| 3 | `them / selves` | `themselves` | vienna-1969.pdf, page 12 |
| 30 | `ter / mination` | `termination` | vienna-1969.pdf, page 12 |
| 33 | `pro / vides` | `provides` | vienna-1969.pdf, page 5 |
| 37 | `arti / cle` | `article` | vienna-1969.pdf, page 2 |
| 39 | `pro / vide.` | `provide` | vienna-1969.pdf, page 5 |
| 4 | `Con / vention` | `convention` | vienna-1969.pdf, page 1 |
| 41 | `agree / ment` | `agreement` | vienna-1969.pdf, page 3 |
| 45 | `with / drawing` | `withdrawing` | vienna-1969.pdf, page 13 |
| 45 | `ar / ticles` | `articles` | vienna-1969.pdf, page 6 |
| 47 | `ex / pressing` | `expressing` | vienna-1969.pdf, page 3 |
| 51 | `pro / cured` | `procured` | vienna-1969.pdf, page 14 |
| 53 | `deroga / tion` | `derogation` | vienna-1969.pdf, page 12 |
| 53 | `in / ternational` | `international` | vienna-1969.pdf, page 2 |
| 54 | `con / tracting` | `contracting` | vienna-1969.pdf, page 3 |
| 56 | `denuncia / tion` | `denunciation` | vienna-1969.pdf, page 12 |
| 57 | `con / tracting` | `contracting` | vienna-1969.pdf, page 3 |
| 59 | `in / tended` | `intended` | vienna-1969.pdf, page 10 |
| 59 | `ap / pears` | `appears` | vienna-1969.pdf, page 4 |
| 60 | `opera / tion` | `operation` | vienna-1969.pdf, page 9 |
| 60 | `pro / visions` | `provisions` | vienna-1969.pdf, page 3 |
| 61 | `im / possibility` | `impossibility` | vienna-1969.pdf, page 16 |
| 62 | `con / sent` | `consent` | vienna-1969.pdf, page 2 |
| 63 | `appli / cation` | `application` | vienna-1969.pdf, page 3 |
| 65 | `settle / ment` | `settlement` | vienna-1969.pdf, page 18 |
| 66 | `interpreta / tion` | `interpretation` | vienna-1969.pdf, page 9 |
| 66 | `Interna / tional` | `international` | vienna-1969.pdf, page 2 |
| 66 | `interpreta / tion` | `interpretation` | vienna-1969.pdf, page 9 |
| 7 | `cir / cumstances` | `circumstances` | vienna-1969.pdf, page 10 |
| 7 | `in / ternational` | `international` | vienna-1969.pdf, page 2 |
| 70 | `ter / mination` | `termination` | vienna-1969.pdf, page 12 |
| 70 | `Conven / tion:` | `convention` | vienna-1969.pdf, page 1 |
| 71 | `interna / tional` | `international` | vienna-1969.pdf, page 2 |
| 75 | `obliga / tion` | `obligation` | vienna-1969.pdf, page 6 |
| 76 | `par / ties` | `parties` | vienna-1969.pdf, page 2 |
| 77 | `com / munication` | `communication` | vienna-1969.pdf, page 21 |
| 77 | `acces / sion` | `accession` | vienna-1969.pdf, page 2 |
| 77 | `Conven / tion.` | `convention` | vienna-1969.pdf, page 1 |
| 77 | `appro / priate,` | `appropriate` | vienna-1969.pdf, page 4 |
| 78 | `notifica / tion` | `notification` | vienna-1969.pdf, page 6 |
| 78 | `in / tended,` | `intended` | vienna-1969.pdf, page 10 |
| 79 | `correc / tion` | `correction` | vienna-1969.pdf, page 21 |
| 79 | `correc / tion` | `correction` | vienna-1969.pdf, page 21 |
| 79 | `pro / posed` | `proposed` | vienna-1969.pdf, page 17 |
| 79 | `correc / tion` | `correction` | vienna-1969.pdf, page 21 |
| 79 | `authen / ticated` | `authenticated` | vienna-1969.pdf, page 10 |
| 80 | `per / form` | `perform` | vienna-1969.pdf, page 9 |
| annex | `con / ciliators,` | `conciliators` | vienna-1969.pdf, page 23 |
| annex | `con / ciliator,` | `conciliator` | vienna-1969.pdf, page 23 |
| annex | `con / ciliators` | `conciliators` | vienna-1969.pdf, page 23 |
| annex | `ap / pointments,` | `appointments` | vienna-1969.pdf, page 23 |
| annex | `Inter / national` | `international` | vienna-1969.pdf, page 2 |
| annex | `ques / tions` | `questions` | vienna-1969.pdf, page 3 |
| preamble | `rela / tions,` | `relations` | vienna-1969.pdf, page 3 |
| preamble | `interna / tional` | `international` | vienna-1969.pdf, page 2 |

## Da vedere a mano

- article preamble: `non` / `interference` (united form `noninterference`)
- article 2: `in` / `written` (united form `inwritten`)
- article 22: `any` / `time` (united form `anytime`)
- article 31: `in` / `connection` (united form `inconnection`)
- article 44: `de` / `nounce,` (united form `denounce`)
- article 44: `to` / `be` (united form `tobe`)
- article 45: `con` / `tinues` (united form `continues`)
- article 46: `con` / `ducting` (united form `conducting`)
- article 50: `to` / `be` (united form `tobe`)
- article 56: `de` / `nounce` (united form `denounce`)
- article 57: `may` / `be` (united form `maybe`)
- article 63: `so` / `far` (united form `sofar`)
- article 72: `tend` / `ing` (united form `tending`)
- article 79: `cor` / `rect` (united form `correct`)
- article annex: `may` / `be` (united form `maybe`)
- article annex: `facil` / `ities` (united form `facilities`)
