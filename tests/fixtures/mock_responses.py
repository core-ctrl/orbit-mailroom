MOCK_CLASSIFICATION_RESPONSE = '''
```json
{
  "category": "Technical Support",
  "confidence": 0.95,
  "priority": "high",
  "sentiment": "negative",
  "product": "Mobile App",
  "summary": "User reporting app crashes on startup on iOS 16",
  "keywords": ["crash", "startup", "iOS 16"]
}
```
'''

MOCK_EXTRACTION_RESPONSE = '''
```json
{
  "product_name": "Mobile App v2.1",
  "issue_description": "App crashes immediately on startup",
  "steps_taken": ["Opened the app"],
  "error_messages": [],
  "urgency_level": "high"
}
```
'''
