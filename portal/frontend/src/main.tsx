import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

function App() {
  const [status, setStatus] = useState<'checking' | 'ready' | 'unavailable'>('checking');
  useEffect(() => {
    const controller = new AbortController();
    async function check() {
      try {
        const response = await fetch('/api/health/ready', {
          cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
        });
        setStatus(response.ok ? 'ready' : 'unavailable');
      } catch {
        if (!controller.signal.aborted) setStatus('unavailable');
      }
    }
    void check();
    const interval = window.setInterval(() => void check(), 10000);
    return () => { controller.abort(); window.clearInterval(interval); };
  }, []);

  return <main>
    <p className="eyebrow">ЛОКАЛЬНЫЙ СТЕНД</p>
    <h1>B2B-портал</h1>
    <p className="intro">Инфраструктура приложения</p>
    <section aria-labelledby="status-title">
      <h2 id="status-title">Состояние подключения</h2>
      <p role="status" className={`status ${status}`}>
        {status === 'checking' ? 'Проверяем соединение с базой…' :
          status === 'ready' ? 'Приложение подключено к базе данных' : 'База данных недоступна'}
      </p>
      <p>Интерфейс и сервер работают в одном контейнере. База данных — в отдельном.</p>
    </section>
    <p className="note">Вход сотрудников, каталог и подключение к 1С появятся на следующих этапах.</p>
  </main>;
}

createRoot(document.getElementById('root')!).render(<App />);
