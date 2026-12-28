# SGLANG=/path/to/sglang make reproduce
test:
	python3 -m unittest discover -s tests -t . -v

smoke:
	python3 -m jsonflow.reproduce configs/smoke.json

reproduce:
	python3 -m jsonflow.reproduce configs/v2.json

pilot-check:
	python3 -m jsonflow.pilot_check configs/v2.json

tables:
	python3 -m jsonflow.analyze --root results/v2
	python3 -m jsonflow.keyorder analyze results/key_order

key-order:
	python3 -m jsonflow.keyorder run configs/key_order.json

.PHONY: test smoke reproduce pilot-check tables key-order
