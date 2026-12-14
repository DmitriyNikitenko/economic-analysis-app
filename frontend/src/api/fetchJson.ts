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