# Kick-off: [Story Name] (example Admin)

## 🎯 Goal
[Concise 1-sentence description of the feature, panel, or report]

## 📐 Interface Skeleton (Mandatory Contract)
```java
// Define Wicket Page/Panel and Model interfaces
public class TargetPanel extends Panel {
    public TargetPanel(String id, IModel<TargetModel> model) {
        super(id, model);
    }
}
```

## 🧩 Reusable Admin Components & Services
* **Existing Wicket Base Classes:** `example.ui.base.BasePage`, `example.ui.components.*`
* **DAO / Model Services:** `example.services.*`, `example.dao.*`
* **Reporting:** Existing POI Excel exporters in `example.reporting.*`

## 🔒 Hermetic Environment & Constraints
* **Build Profile:** `mvn clean install -P test` (Wicket mode: development, uses `test_context.xml`).
* **Markup Rule:** Every `wicket:id` in HTML must match Java component hierarchy 1:1.
* **Model Rule:** Wrap entities in `IModel` (e.g. `LoadableDetachableModel`). Never hold direct entity references in component fields.
