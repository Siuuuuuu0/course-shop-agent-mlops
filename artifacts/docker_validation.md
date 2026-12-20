# Проверка Docker-сервиса

20 декабря 2026 года в WSL собран образ `course-shop-agent:1.0.0` командой `docker build -t course-shop-agent:1.0.0 .`. При сборке локальный quality gate кандидата прошёл с 1,00. Образ использует `requirements-service.txt` с зависимостями API; MLflow используется в локальном pipeline и Registry. Сервис запущен командой `docker run -d --name course-shop-agent -p 8000:8000 --env-file .env course-shop-agent:1.0.0`.

HTTP smoke-test `python scripts/smoke_test.py` прошёл: `/health` и `/ask` вернули успешные ответы. `/version` показал `qwen3.6-27b`. После возврата интерфейса корневой маршрут `/`, `/static/chat.css` и `/static/chat.js` вернули HTTP 200; Swagger доступен по `/docs`.

После проверки запущен только контейнер `course-shop-agent`; прежние контейнеры находятся в состоянии `Exited`.
