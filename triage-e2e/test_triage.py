
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError
from collections import defaultdict


BASE_URL = "http://localhost:80"

CASES_FILE = Path("cases/triage_cases.json")
SCREENSHOTS_DIR = Path("screenshots")

SCREENSHOTS_DIR.mkdir(exist_ok=True)


def load_cases():
    with open(CASES_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def configure_patient(page, patient):
    """
    Configura los datos del paciente mediante los botones
    y controles de la interfaz.
    """

    # Respondiente
    respondent = patient["respondiente"].lower()

    page.locator(
        f"label[for='{respondent}']"
    ).click()

    # Sexo
    gender = patient["sexo"].lower()

    page.locator(
        f"label[for='{gender}']"
    ).click()

    # Edad
    page.locator(
        "#edad"
    ).fill(str(patient["edad"]))

    # Embarazo
    if gender == "mujer" and str(patient["embarazo"]) == "si":
        page.locator("label[for='emb_si']").click()

def initialize_local_storage(page):
    page.add_init_script("""
        localStorage.setItem(
            "currentSession",
            JSON.stringify({
                dni: "43244598",
                nombre: "Franco",
                apellido: "Callero"
            })
        );

        localStorage.setItem(
            "users",
            JSON.stringify([
                {
                    apellido: "Callero",
                    dni: "43244598",
                    mail: "fcallero@frba.utn.edu.ar",
                    nombre: "Franco",
                    password: "91QAMAvqs#"
                }
            ])
        );
    """)


def execute_case(page, case):
    case_id = case["id"]

    print(f"\nExecuting: {case_id}")
    print(f"Category: {case['category']}")

    try:
        patient = case["input"]

        # inicializar el localstorage antes de abrir la app
        initialize_local_storage(page)

        # 1. Abrir la aplicación
        page.goto(BASE_URL)
    
        # 2. Configurar datos del paciente
        configure_patient(page, patient)
        
        # 3. Click to narrar sintomas
        page.get_by_test_id("narrar-sintomas").click()

         # 3. Completar narrativa
        page.locator(
            "#narrativa"
        ).fill(patient["narrativa"])
        

        # 4. Enviar consulta
        page.locator(
            "#send-narrative-btn"
        ).click()

        # 5. Esperar el resultado del triaje
        result = page.locator("#final-triage-level")

        result.wait_for(
            state="visible",
            timeout=1200000
        )

        # 6. Obtener resultado real
        actual_level = result.inner_text()

        # 7. Comparar resultados
        expected = case["expected"]

        level_match = (
            expected["nivel"].casefold() in actual_level.casefold()
        )

        passed = level_match 

        print(f"Expected level: {expected['nivel']}")
        print(f"Actual level:   {actual_level}")

        print("RESULT:", "PASS" if passed else "FAIL")

        if not passed:
            page.screenshot(
                path=str(SCREENSHOTS_DIR / f"{case_id}.png"),
                full_page=True
            )

        return {
            "id": case_id,
            "status": "PASS" if passed else "FAIL",
            "expected": expected,
            "actual": {
                "nivel": actual_level.strip()
            },
            "category": case['category']
        }

    except Exception as error:
        print(f"ERROR: {error}")

        page.screenshot(
            path=str(SCREENSHOTS_DIR / f"{case_id}_error.png"),
            full_page=True
        )

        return {
            "id": case_id,
            "status": "ERROR",
            "error": str(error)
        }


def main():
    cases = load_cases()
    results = []

    with sync_playwright() as playwright:

        browser = playwright.chromium.launch(
            headless=True
        )

        for case in cases:

            # Cada caso utiliza una página independiente.
            page = browser.new_page()

            result = execute_case(page, case)
            results.append(result)

            page.close()

        browser.close()

    # Resumen final
    passed = sum(r["status"] == "PASS" for r in results)
    failed = sum(r["status"] == "FAIL" for r in results)
    errors = sum(r["status"] == "ERROR" for r in results)

    print("\n========== TEST SUMMARY ==========")
    print(f"Total:  {len(results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Errors: {errors}")
    print("==================================")

    """
    {
                "id": case_id,
                "status": "PASS" if passed else "FAIL",
                "expected": expected,
                "actual": {
                    "nivel": actual_level.strip()
                },
                "category": case['category']
            }
    """
    # Resumen por categoría
    summary = defaultdict(lambda: {"total": 0, "hits": 0})

    for result in results:
        category = result["category"]

        summary[category]["total"] += 1

        if result["status"] == "PASS":
            summary[category]["hits"] += 1

    # Orden de presentación
    category_order = ["Emergencia", "Urgente", "No-urgente"]

    print("\n========================== TEST SUMMARY ==========================")
    print(f"{'Categoría':<15} {'Total de casos':<18} {'Aciertos':<12} {'% Aciertos':<12}")
    print("-" * 65)

    total_cases = 0
    total_hits = 0

    for category in category_order:
        if category not in summary:
            continue

        total = summary[category]["total"]
        hits = summary[category]["hits"]
        percentage = (hits / total * 100) if total > 0 else 0

        total_cases += total
        total_hits += hits

        print(f"{category:<15} {total:<18} {hits:<12} {percentage:.2f}%")

    print("-" * 65)

    overall_percentage = (total_hits / total_cases * 100) if total_cases > 0 else 0

    print(f"{'TOTAL':<15} {total_cases:<18} {total_hits:<12} {overall_percentage:.2f}%")
    print("=" * 65)


if __name__ == "__main__":
    main()
