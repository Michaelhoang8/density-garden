# A garden in a drop of blood

Every flower is a real cell from one person’s blood, 2,638 of them. Cells that do the same job use the same genes, and they grow in patches. Can you work out who lives where?

![Seed packets for five kinds of blood cell. Picking one makes its cells bloom, and a sign gets planted. Then the computer draws its own fences](docs/images/garden.webp)

**Try it:** download [`blood/index.html`](blood/index.html) and open it. It’s one file and works offline.

Pick a seed packet, like T cells. Every cell using that gene blooms, and you plant the sign where they’re thickest. Then let the computer try: a slider sets how far apart neighbours can be, and it draws its own fences. Too short and everyone’s a stranger. Too long and it’s all one patch.

## The full app

The garden is a small piece of this. The app starts from the raw counts, 32,738 genes in 2,700 cells, and lets you change every step.

![The full app, with every cell on a map and settings beside it](docs/images/cells.webp)

- **Look up any gene in any cell**, and trace a dot back to its line in the original file.
- **Leave out broken cells**, and see exactly which ones went and why.
- **Change the settings and run it again.** The last good picture stays until the new one is finished. If the new one fails, nothing is lost.
- **Save any group of cells** as a spreadsheet, or the whole result with its settings and the exact code that made it.

```sh
python -m venv .runtime/venv
.runtime/venv/bin/python -m pip install -r requirements.txt
.runtime/venv/bin/python serve.py --port 8917
```

Open http://127.0.0.1:8917. On Windows, use `.runtime/venv/Scripts/python.exe`. It’s tested on Python 3.13.

The same steps also run as a [Nextflow](workflow/main.nf) pipeline in Docker, which skips any step that hasn’t changed.

<details>
<summary><b>Good to know</b></summary>

- The cells come from one healthy person. All we have is counts, and nothing here says who it was.
- Nobody labelled the cells. The five seed packets use genes that are well known for telling blood cells apart.
- The map squashes 20 measurements into 2, so don’t read much into the gaps. The patches use all 20.
- Zero copies of a gene means the machine didn’t catch any. The gene may still be on.
- This is for exploring. It can’t tell anyone if they’re sick.
- More: [every step, exactly](docs/METHOD.md), [how it’s built](docs/ARCHITECTURE.md), [how it was tested](docs/VALIDATION.md), [how to run it](docs/RUNBOOK.md), [where it all comes from](docs/PROVENANCE.md). The first version, with made-up dots, is at `/legacy/`.

</details>

## Checking it

```sh
npm ci && npm test
python -m unittest discover -s tests
python scripts/verify_reference.py
```

The garden’s fences are drawn twice, by JavaScript in the page and by scikit-learn in Python. They agree at every setting on the slider. The last command shares no code with the app and works out the whole analysis again from the original file.

## Credit

Cells: [3k PBMCs from a healthy donor](https://www.10xgenomics.com/datasets/3-k-pbm-cs-from-a-healthy-donor-1-standard-1-1-0), 10x Genomics, 2016, [CC BY 4.0](sources/pbmc3k/CC-BY-4.0.txt).

Code: MIT licence. Fonts: Sansita Swashed and Hanken Grotesk, under the SIL Open Font License.
