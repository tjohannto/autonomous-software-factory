# Kick-off: [Story Name] (Example Admin App)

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

## 🧩 Reusable Admin App Components & Services
* **Existing Wicket Base Classes:** `com.example.admin.ui.base.BasePage`, `com.example.admin.ui.components.*`
* **DAO / Model Services:** `com.example.admin.services.*`, `com.example.admin.dao.*`
* **Reporting:** Existing POI Excel exporters in `com.example.admin.reporting.*`

## 🔒 Hermetic Environment & Constraints
* **Build Profile:** `mvn clean install -P test` (Wicket mode: development, uses `test_context.xml`).
* **Markup Rule:** Every `wicket:id` in HTML must match Java component hierarchy 1:1.
* **Model Rule:** Wrap entities in `IModel` (e.g. `LoadableDetachableModel`). Never hold direct entity references in component fields.
