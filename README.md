# PropertyPixel

A small React app that guesses whether a Sydney apartment building was built before 1990. It looks at a photo of the whole building, the NSW strata plan registration date and old aerial photos. It runs on your own machine with no paid API calls.

The research behind the choices is in [docs/RESEARCH.md](docs/RESEARCH.md).

## Run it

Backend (Python 3.10+):

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
pip install -r requirements.txt
uvicorn app:app --port 8000
```

The first request downloads the CLIP model (about 600 MB).

Frontend (Node 18+), in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, type an address like `5/20 Bayley Street Marrickville` and add a photo, a screenshot or an image link.

## Screenshots work as they are

You can upload a phone screenshot of a listing photo straight from the app you browse with. The backend cuts the photo out of the white screen around it before it scores it.

## Teaching it with your own photos

Put photos in `backend/examples/old` (built before 1990) and `backend/examples/new` (built 1990 or later), then restart the backend. They are blended into what the CLIP engine compares against. Crop each photo to the building.

## Tests

```bash
cd backend
pytest tests/test_logic.py       # fast, no network
pytest tests/test_examples.py    # checks the 7 example buildings against live NSW data
```

## How the score is made

- The photo gives the engine's chance that the building is pre-1990.
- In the title records, a strata plan registered before 1990 counts strongly for pre-1990. A later date counts a little for newer, because many old blocks were converted to strata later.
- The two are blended into one verdict. Aerial photos from 1943 onwards are shown for you to check by eye.

Data © NSW Government (Spatial Services, Department of Planning). Aerial imagery CC BY 4.0.
