class NotionKitError(Exception):
    """Richiesta che non si può fare; il messaggio dice perché.

    Gli errori che arrivano da Notion restano quelli di `notion_client.errors`.
    """
