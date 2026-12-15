.DEFAULT_GOAL := help

PYTHON ?= python3
COMPOSE := docker compose -f docker/docker-compose.yml
MONITORING := $(COMPOSE) -f docker/docker-compose.monitoring.yml
KUBECTL ?= kubectl
KUBE := "$(KUBECTL)" -n ringkasbencana

.PHONY: help up down monitoring test k8s-deploy k8s-monitoring k8s-test k8s-status
help:
	@printf '%s\n' 'make up              Jalankan aplikasi dengan Docker Compose' \
	  'make monitoring      Jalankan aplikasi, Prometheus, dan Grafana dengan Compose' \
	  'make test            Uji inferensi dan pengambilan metrik dari port lokal' \
	  'make down            Hentikan layanan Docker Compose' \
	  'make k8s-deploy      Deploy aplikasi ke klaster kind yang sudah disiapkan' \
	  'make k8s-monitoring  Pasang Prometheus dan Grafana di klaster yang sama' \
	  'make k8s-test        Uji inferensi dan monitoring di klaster kind' \
	  'make k8s-status      Tampilkan pod, service, dan HPA'

up:
	$(COMPOSE) up --build -d

monitoring:
	$(MONITORING) up --build -d

test:
	$(PYTHON) monitoring/check_prometheus.py

down:
	$(MONITORING) down

k8s-deploy:
	KUBECTL="$(KUBECTL)" bash k8s/deploy.sh

k8s-monitoring:
	$(KUBE) apply -k monitoring/
	$(KUBE) rollout status deployment/prometheus --timeout=300s
	$(KUBE) rollout status deployment/grafana --timeout=300s

k8s-test:
	$(KUBE) rollout status deployment/backend --timeout=120s
	$(KUBE) rollout status deployment/model-service --timeout=600s
	KUBECTL="$(KUBECTL)" $(PYTHON) monitoring/check_prometheus.py --kubernetes

k8s-status:
	$(KUBE) get pods,svc,hpa
