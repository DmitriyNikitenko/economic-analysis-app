// Функция получает файл по указанному адресу,
// проверяет успешность HTTP-запроса и преобразует ответ в JSON
function resolveUrl(url: string): string {
    // На GitHub Pages приложение живёт в подпапке /<repo>/,
    // поэтому абсолютные пути /data/... нужно дополнить BASE_URL.
    if (/^[a-z]+:/i.test(url) || url.startsWith("//")) {
        return url;
    }
    return `${import.meta.env.BASE_URL}${url.replace(/^\/+/, "")}`;
}

export async function fetchJson<T>(url: string): Promise<T> {
    const resolvedUrl = resolveUrl(url);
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
    const resolvedUrl = resolveUrl(url);
    const response = await fetch(resolvedUrl);

    if (response.status === 404) {
        return null;
    }

    if (!response.ok) {
        throw new Error(
            `Ошибка загрузки ${resolvedUrl}: ${response.status} ${response.statusText}`
        );
    }

    return (await response.json()) as T;
}
