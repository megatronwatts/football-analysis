# GPU worker image for RunPod. Contains code + dependencies + best.pt.
# No VLM: the scoreboard is read by scoreboard_ocr.py with the digit templates in models/digit_templates.npz.
FROM pytorch/pytorch:2.4.1-cuda12.1-cudnn9-runtime

ENV PYTHONUNBUFFERED=1 \
    SKIP_PIP_INSTALL=1 \
    PORT=8000

WORKDIR /app

# torch is already in the base image; pip sees it as satisfied
COPY gpu/requirements.txt gpu/requirements.txt
RUN pip install --no-cache-dir -r gpu/requirements.txt

COPY best.pt ./best.pt
COPY utils ./utils
COPY trackers ./trackers
COPY minimap.py minimap_tracker.py analytics.py match_stats.py screen_config.py scoreboard_ocr.py team_ocr.py teams.py match_clock.py ./
COPY models/digit_templates.npz models/letter_templates.npz models/minimap_markers.npz models/minimap_background.png ./models/
COPY gpu ./gpu

EXPOSE 8000
CMD ["bash", "gpu/start.sh"]
