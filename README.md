# Tipiṭaka

The Pāli canon as a study notebook: Sutta Piṭaka root texts with Bhikkhu Sujato's English, doctrinal matrices, themes, study paths and practice guides.

**Read it at https://roydsouza.github.io/Tipitaka/** · Tools: [Pali NLP](https://roydsouza.github.io/Pali_NLP/)

## How it's built

The site is built with [Quartz](https://quartz.jzhao.xyz/) from a private Obsidian vault. `scripts/export_vault.py` copies the vault into `content/`: it leaves out the vault's working files, practice logs, and build data and code; turns links to unpublished pages into plain text; and refuses to publish if a private reference is left. GitHub Actions builds and deploys on every push to `main`.

```sh
python3 scripts/export_vault.py   # vault -> content/
npx quartz build --serve          # preview at http://localhost:8080
```

Sources: SuttaCentral / Bilara (CC0); CSCD (tipitaka.org) for the commentaries; Digital Pāḷi Dictionary (CC BY-NC-SA 4.0). Site software: Quartz (MIT, `LICENSE.txt`).
