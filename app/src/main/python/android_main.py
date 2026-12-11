"""Точка входа для Android: запускает неизменённое ядро Flowseal через его же main().

Ядро крутится в цикле: restart() останавливает сервер (закрывает все соединения
и пулы WebSocket/HTTP2) и сразу поднимает его заново на том же порту.
Нужно при смене сети: старые сокеты привязаны к прежнему интерфейсу и зависают.
"""
import sys

_loop = None
_stop = None
_restart_pending = False


def run(argv, log_file):
    sys.argv = ["tg_ws_proxy", *list(argv), "--log-file", log_file]
    import asyncio
    import logging
    import proxy.tg_ws_proxy as core

    orig_run = core._run
    log = logging.getLogger("tg-ws-proxy")

    async def run_loop(stop_event=None):
        global _loop, _stop, _restart_pending
        _loop = asyncio.get_running_loop()
        while True:
            _restart_pending = False
            _stop = asyncio.Event()
            await orig_run(_stop)
            if not _restart_pending:
                break
            log.info("Перезапуск ядра после смены сети")
            await asyncio.sleep(0.5)

    # main() вызывает asyncio.run(_run()) — подменяем _run на цикл с перезапуском.
    core._run = run_loop
    core.main()


def restart():
    """Перезапускает ядро (вызывается из Kotlin при смене сети). True, если запрос принят."""
    global _restart_pending
    loop, stop = _loop, _stop
    if loop is None or stop is None:
        return False
    _restart_pending = True
    loop.call_soon_threadsafe(stop.set)
    return True


def set_no_secure(value):
    """Задаёт режим TLS для CF-прокси/worker (порт 80 без TLS / 443 с TLS).

    Флаг proxy_config.disable_secure ядро читает при каждом новом подключении;
    пул HTTP/2 пересоздаётся при перезапуске ядра (restart()).
    Возвращает True, если режим изменился.
    """
    from proxy.config import proxy_config

    value = bool(value)
    if proxy_config.disable_secure == value:
        return False
    proxy_config.disable_secure = value
    import logging
    logging.getLogger("tg-ws-proxy").info(
        "TLS для CF %s", "выключен (порт 80)" if value else "включён (порт 443)")
    return True
