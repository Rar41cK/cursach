# Инструкция администратора

Все команды выполняются из корня проекта. Кластеры рассчитаны на учебный компьютер с Docker. Для Kubernetes понадобятся kind 0.31 и kubectl, совместимый с Kubernetes 1.34. Для Swarm вложенные Docker-узлы требуют поддержки привилегированных Linux-контейнеров. Используйте отдельный стенд для демонстрации.

## Docker Compose

```bash
docker compose ps
docker compose logs -f --tail 30 api worker
docker compose exec -T worker getent hosts db redis
docker compose exec -T web getent hosts api
docker compose exec -T redis redis-cli ping
PYTHONPATH=backend python3 -m unittest discover -s tests -v
```

Чтобы проверить отложенную обработку, остановите `worker` и `redis` командой `docker compose stop worker redis`, создайте обращение в браузере и проверьте статус «На маршрутизации». Выполните `docker compose start redis worker`, обновите список и просмотрите историю. Команда `docker compose restart db` сохраняет именованный том. Для остановки платформы выполните `docker compose down`.

Резервная копия и проверка восстановления:

```bash
backup=$(./scripts/backup-compose.sh)
./scripts/verify-backup-compose.sh "$backup"
```

Проверка восстанавливает данные в отдельную базу, показывает счётчики заявок и событий и удаляет временную базу. Основная база продолжает обслуживать приложение. Архив содержит данные пользователей и должен храниться с ограниченным доступом.

## Трёхузловой Docker Swarm

```bash
docker compose build
./scripts/swarm-local.sh
docker exec helpdesk-course-manager docker node ls
docker exec helpdesk-course-manager docker stack services helpdesk
docker exec helpdesk-course-manager docker stack ps helpdesk
python3 tests/smoke.py --url http://127.0.0.1:8081 --version local
```

`swarm-local.sh` создаёт один manager и два worker, конфигурирует внутренний реестр, размещает PostgreSQL на узле с меткой `helpdesk-storage=true`, создаёт Docker Secrets и развёртывает стек. Узлы Swarm вложены в отдельные контейнеры, кластер Docker Desktop при этом не переводится в режим Swarm. Nginx доступен на локальном порту 8081.

На одном из рабочих узлов найдите контейнер задачи API по метке `com.docker.swarm.service.name=helpdesk_api`. Остановите его через `docker exec ИМЯ_УЗЛА docker kill ИДЕНТИФИКАТОР`, повторите smoke-тест и проверьте в `docker stack ps`, что Swarm создал задачу с новым ID. Чтобы приостановить стенд и сохранить узловые тома, выполните:

```bash
docker stop helpdesk-course-manager helpdesk-course-worker-a helpdesk-course-worker-b helpdesk-course-registry
```

## Трёхузловой Kubernetes и локальный реестр

```bash
export KUBECONFIG="$PWD/.kubeconfig"
export KUBE_CONTEXT=kind-helpdesk-course
kind create cluster --name helpdesk-course --image kindest/node:v1.34.0 \
  --config deploy/kind.yaml --kubeconfig "$KUBECONFIG" --wait 120s
prefix=$(./scripts/kind-registry.sh)
version=demo-01
./scripts/publish-local.sh "$prefix" "$version"
./scripts/bootstrap-k8s.sh
./scripts/deploy-k8s.sh "$prefix/helpdesk-web:$version" "$prefix/helpdesk-backend:$version"
./scripts/verify-k8s.sh "$version"
kubectl -n helpdesk get pods,svc,pvc -o wide
kubectl -n helpdesk port-forward svc/web 8082:8080
```

Приложение доступно на [http://127.0.0.1:8082](http://127.0.0.1:8082), пока работает последняя команда. Для испытания удалите только один Pod API командой `kubectl -n helpdesk delete pod ИМЯ` и сравните имена Pod до и после. Для отката локального релиза повторно запустите `deploy-k8s.sh` с парой тегов предыдущей версии или выполните `kubectl -n helpdesk rollout undo deployment/api` для отдельного учебного опыта. Затем проверьте фактический тег и состояние заявок.

Для учебного сравнения проверьте заявку категории «Программы» масштаба «Весь отдел». В базовой версии она поступает в очередь поддержки ПО. Итоговый релиз направляет её в очередь координации массовых сбоев. Для автоматической проверки передайте `--category software --queue major_incidents` сценарию `verify-k8s.sh`.

## GitHub Actions и GHCR

Workflow файла `.github/workflows/pipeline.yaml` запускает модульные и интеграционные проверки для pull request. В основной ветке после тестов собираются образы для Linux AMD64 и ARM64, публикуются в GHCR и маркируются полным SHA коммита. По умолчанию deploy выполняется на временном трёхузловом кластере kind в GitHub Actions. Workflow подключает GHCR, ожидает готовности rollout, сверяет версию API и прогоняет путь заявки. Временный стенд живёт до конца задания.

Для постоянного учебного стенда создайте окружение `classroom`, зарегистрируйте на доверенной машине runner с меткой `helpdesk-k8s` и доступом к kubeconfig, затем укажите **на уровне репозитория** переменные `KUBE_CONTEXT` и `KUBECONFIG_PATH`. В окружении `classroom` задайте секреты `USER_PASSWORD` и `OPERATOR_PASSWORD`, совпадающие с действующими учётными записями стенда. Подготовьте пространство `helpdesk` и секрет `helpdesk-config` командой bootstrap. Если пакеты GHCR закрыты, добавьте pull secret с правом чтения пакетов к ServiceAccount `default` пространства `helpdesk`. Runner должен иметь `kubectl`, Python 3 и Bash. Следующее обновление ветки `main` пройдёт в постоянный кластер.

Перед масштабированием за пределы учебного стенда потребуются TLS на входе, отдельные непривилегированные учётные записи PostgreSQL, ограничение входов и хранилище с подходящей отказоустойчивостью. При разборе журналов связывайте события по `ticket=<ID>`.
