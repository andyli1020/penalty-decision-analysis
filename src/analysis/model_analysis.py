import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent
plt.rcParams['font.sans-serif'] = ['SimHei']  
plt.rcParams['axes.unicode_minus'] = False  

def run_model():
    input_file = PROJECT_ROOT / "output" / "analysis_results" / "penalty_features.csv"
    output_dir = PROJECT_ROOT / "output" / "analysis_results"
    
    print("="*50)
    print("加载特征数据...")
    df = pd.read_csv(input_file)
    
    target_col = 'feat_has_fine'
    
    drop_cols = [
        'feat_has_fine', 
        'feat_fine_amount', 
        'feat_fine_bin', 
        'feat_fine_to_income_ratio',
        'feat_severity_score'  
    ]
    
    features = [c for c in df.columns if c not in drop_cols]
    
    X = df[features]
    y = df[target_col]
    
    print(f"目标变量: {target_col} (1=有罚款, 0=无罚款)")
    print(f"样本总数: {len(df)}")
    print(f"特征数量: {len(features)}")
    print(f"正样本(有罚款)比例: {y.mean():.1%}")
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    print("\n训练随机森林分类器...")
    rf = RandomForestClassifier(n_estimators=100, max_depth=5, random_state=42, class_weight='balanced')
    rf.fit(X_train, y_train)
    
    y_pred = rf.predict(X_test)
    print("\n[模型评估报告 - 测试集]")
    print(classification_report(y_test, y_pred))
    
    importances = rf.feature_importances_
    feat_imp_df = pd.DataFrame({
        'Feature': features,
        'Importance': importances
    }).sort_values(by='Importance', ascending=False)
    
    print("\n[Top 10 最重要特征]")
    print(feat_imp_df.head(10).to_string(index=False))
    
    print("\n保存特征重要性图表...")
    plt.figure(figsize=(10, 8))
    sns.barplot(x='Importance', y='Feature', data=feat_imp_df.head(15), palette='viridis')
    plt.title('决定是否被“罚款”的核心特征重要性 (Top 15)')
    plt.xlabel('特征重要性得分 (Gini Importance)')
    plt.ylabel('特征名称')
    plt.tight_layout()
    
    import os
    save_path = os.path.join(output_dir, 'feature_importance_rf.png')
    plt.savefig(save_path)
    print(f"特征重要性图表已保存至: {save_path}")
    print("="*50)

if __name__ == "__main__":
    run_model()
