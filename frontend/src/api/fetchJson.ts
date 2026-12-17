// Функция получает файл по указанному адресу,
// проверяет успешность HTTP-запроса и преобразует ответ в JSON 
export async function fetchJson<T>(url: string): Promise<T> {
    // На GitHub Pages приложение живёт в подпапке /<repo>/,
    // поэтому абсолютные пути /data/... нужно дополнить BASE_URL.
    const resolvedUrl = /^https?:\/\//.test(url)
        ? url
        : `${import.meta.env.BASE_URL}${url.replace(/^\/+/, '')}`;

    const response = await fetch(resolvedUrl);

    if (!response.ok) {
        throw new Error(`Ошибка загрузки ${resolvedUrl}: HTTP ${response.status}`);
    }

    return (await response.json()) as T;
}

// Необязательная загрузка JSON для тепловой карты.
// Если файл отсутствует (404), возвращаем null,
// не прерывая загрузку остальных данных.
export async function fetchJsonOptional<T>(
    url: string
): Promise<T | null> {
    const response = await fetch(url);

    if (response.status === 404) {
        return null;
    }

    if (!response.ok) {
        throw new Error(
            `Ошибка загрузки ${url}: ${response.status} ${response.statusText}`
        );
    }

    return (await response.json()) as T;
}
