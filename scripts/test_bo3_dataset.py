from ai.agents.color_agent.dataset_loader import load_bo3_dataset


dataset = load_bo3_dataset()

print("Nombre de lignes :", len(dataset))
print("Colonnes :", dataset.column_names)

print("\nPremier exemple :")
print(dataset[0])