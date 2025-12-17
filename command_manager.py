import yaml
import os
import sqlite3
from typing import Dict, List, Any

class CommandManager:
    def __init__(self, config: Dict[str, Any], base_dir: str):
        self.config = config
        # 使用base_dir构建数据库和初始数据文件的绝对路径
        self.command_db_path = os.path.join(base_dir, config['command_db']['path'])
        # 检查initial_data配置项是否存在
        self.initial_data_path = os.path.join(base_dir, config['command_db']['initial_data']) if 'initial_data' in config['command_db'] else None
        self.commands = {}
        self.initialize_database()
        self.load_initial_commands()
    
    def initialize_database(self):
        """初始化SQLite数据库"""
        conn = sqlite3.connect(self.command_db_path)
        cursor = conn.cursor()
        
        # 创建命令表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS commands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                command TEXT NOT NULL,
                description TEXT NOT NULL,
                permission TEXT NOT NULL,
                android_versions TEXT NOT NULL,
                category TEXT NOT NULL,
                requires_file BOOLEAN NOT NULL,
                file_type TEXT,
                details TEXT NOT NULL,
                example TEXT NOT NULL,
                usage TEXT NOT NULL,
                is_custom BOOLEAN NOT NULL DEFAULT 0
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def load_initial_commands(self, force_reload=False):
        """加载初始命令数据（优化版本，减少数据库连接次数）
        
        Args:
            force_reload: 是否强制重新加载所有命令，而不管它们是否已存在
        """
        # 检查初始数据文件路径是否存在
        if self.initial_data_path is None:
            return  # 如果没有初始数据文件路径，直接返回
        
        if os.path.exists(self.initial_data_path):
            with open(self.initial_data_path, 'r', encoding='utf-8') as f:
                initial_commands = yaml.safe_load(f)
            
            conn = sqlite3.connect(self.command_db_path)
            cursor = conn.cursor()
            
            # 如果是强制重新加载，则获取已存在的命令（用于保留自定义命令的检查）
            # 否则，获取已存在的非自定义命令（用于避免重复加载）
            if force_reload:
                existing_commands = set()  # 不检查，直接重新加载所有命令
            else:
                cursor.execute('SELECT command FROM commands WHERE is_custom = 0')
                existing_commands = set(row[0] for row in cursor.fetchall())
            
            conn.close()
            
            # 准备要添加的命令
            commands_to_add = []
            for category, commands in initial_commands.items():
                for cmd in commands:
                    if force_reload or cmd['command'] not in existing_commands:
                        commands_to_add.append(cmd)
            
            # 使用事务添加命令，减少数据库连接开销
            if commands_to_add:
                conn = sqlite3.connect(self.command_db_path)
                cursor = conn.cursor()
                
                # 开始事务
                conn.execute('BEGIN TRANSACTION')
                
                success_count = 0
                error_count = 0
                
                try:
                    for cmd in commands_to_add:
                        try:
                            # 检查必要字段是否存在
                            if all(key in cmd for key in ['command', 'description', 'permission', 'android_versions', 'category', 'requires_file', 'details', 'example', 'usage']):
                                cursor.execute('''
                                    INSERT INTO commands (command, description, permission, android_versions, 
                                                         category, requires_file, file_type, details, example, usage, is_custom)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                ''', (
                                    cmd['command'],
                                    cmd['description'],
                                    cmd['permission'],
                                    cmd['android_versions'],
                                    cmd['category'],
                                    cmd['requires_file'],
                                    cmd.get('file_type', None),
                                    cmd['details'],
                                    cmd['example'],
                                    cmd['usage'],
                                    0  # 初始命令的is_custom为0
                                ))
                                success_count += 1
                            else:
                                print(f"DEBUG: 跳过缺少必要字段的命令: {cmd['command']}")
                                error_count += 1
                        except Exception as e:
                            print(f"DEBUG: 单个命令插入失败: {cmd['command']}, 错误: {e}")
                            error_count += 1
                    
                    # 提交事务
                    conn.commit()
                    print(f"DEBUG: 成功加载 {success_count} 条初始命令，跳过/失败 {error_count} 条")
                except Exception as e:
                    print(f"DEBUG: 批量添加初始命令事务失败: {e}")
                    conn.rollback()
                finally:
                    conn.close()
            
            print(f"DEBUG: 处理了 {len(commands_to_add)} 条命令")
        else:
            print(f"DEBUG: 初始数据文件不存在: {self.initial_data_path}")
    
    def command_exists(self, command: str) -> bool:
        """检查命令是否已存在"""
        conn = sqlite3.connect(self.command_db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM commands WHERE command = ?', (command,))
        exists = cursor.fetchone() is not None
        conn.close()
        return exists
    
    def add_command(self, command_data: Dict[str, Any]) -> bool:
        """添加新命令"""
        conn = sqlite3.connect(self.command_db_path)
        cursor = conn.cursor()
        
        try:
            # 调试信息
            print(f"DEBUG: 正在添加命令到数据库: {command_data['command']}")
            print(f"DEBUG: 数据库路径: {self.command_db_path}")
            
            cursor.execute('''
                INSERT INTO commands (command, description, permission, android_versions, 
                                     category, requires_file, file_type, details, example, usage, is_custom)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                command_data['command'],
                command_data['description'],
                command_data['permission'],
                command_data['android_versions'],
                command_data['category'],
                command_data['requires_file'],
                command_data.get('file_type', None),
                command_data['details'],
                command_data['example'],
                command_data['usage'],
                1  # 确保从API添加的命令始终标记为自定义命令
            ))
            conn.commit()
            
            # 调试信息
            print(f"DEBUG: 命令添加成功，影响行数: {cursor.rowcount}")
            
            conn.close()
            return True
        except Exception as e:
            print(f"DEBUG: 添加命令失败: {e}")
            conn.close()
            return False
    
    def get_commands_by_category(self) -> Dict[str, List[Dict[str, Any]]]:
        """按分类获取所有命令"""
        print("DEBUG: 从数据库获取命令...")
        conn = sqlite3.connect(self.command_db_path)
        # 设置数据库连接的文本工厂为UTF-8，忽略无法解码的字符
        conn.text_factory = lambda b: b.decode('utf-8', 'ignore')
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM commands ORDER BY category')
        rows = cursor.fetchall()
        conn.close()
        
        print(f"DEBUG: 从数据库获取到 {len(rows)} 条命令")
        
        result = {}
        for row in rows:
            try:
                cmd_dict = {
                    'id': row[0],
                    'command': row[1],
                    'description': row[2],
                    'permission': row[3],
                    'android_versions': row[4],
                    'category': row[5],
                    'requires_file': bool(row[6]),
                    'file_type': row[7],
                    'details': row[8],
                    'example': row[9],
                    'usage': row[10],
                    'is_custom': bool(row[11])
                }
                
                if row[5] not in result:
                    result[row[5]] = []
                result[row[5]].append(cmd_dict)
            except Exception as e:
                print(f"DEBUG: 处理命令时出错: {e}, 命令ID: {row[0]}")
                continue
        
        print(f"DEBUG: 按分类组织后: {result.keys()}")
        return result
    
    def clear_non_custom_commands(self):
        """清除数据库中的所有非自定义命令（优化版本，使用更高效的删除语句）"""
        conn = sqlite3.connect(self.command_db_path)
        cursor = conn.cursor()
        
        try:
            # 使用事务提高删除性能
            conn.execute('BEGIN TRANSACTION')
            cursor.execute('DELETE FROM commands WHERE is_custom = 0')
            conn.commit()
            print("DEBUG: 已清除所有非自定义命令")
        except Exception as e:
            print(f"DEBUG: 清除非自定义命令失败: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def search_commands(self, query: str) -> List[Dict[str, Any]]:
        """搜索命令"""
        conn = sqlite3.connect(self.command_db_path)
        # 设置数据库连接的文本工厂为UTF-8，忽略无法解码的字符
        conn.text_factory = lambda b: b.decode('utf-8', 'ignore')
        cursor = conn.cursor()
        
        # 调试信息
        print(f"DEBUG: 正在执行本地搜索查询: {query}")
        print(f"DEBUG: 数据库路径: {self.command_db_path}")
        
        # 搜索命令、描述、详情、用法等字段
        cursor.execute('''
            SELECT * FROM commands WHERE 
            command LIKE ? OR 
            description LIKE ? OR 
            details LIKE ? OR 
            usage LIKE ? OR
            example LIKE ?
            ORDER BY category
        ''', (f'%{query}%', f'%{query}%', f'%{query}%', f'%{query}%', f'%{query}%'))
        
        rows = cursor.fetchall()
        conn.close()
        
        # 调试信息
        print(f"DEBUG: 搜索查询返回了 {len(rows)} 条结果")
        
        result = []
        for row in rows:
            try:
                cmd_dict = {
                    'id': row[0],
                    'command': row[1],
                    'description': row[2],
                    'permission': row[3],
                    'android_versions': row[4],
                    'category': row[5],
                    'requires_file': bool(row[6]),
                    'file_type': row[7],
                    'details': row[8],
                    'example': row[9],
                    'usage': row[10],
                    'is_custom': bool(row[11])
                }
                result.append(cmd_dict)
            except Exception as e:
                print(f"DEBUG: 处理命令时出错: {e}, 命令ID: {row[0]}")
                continue
        
        return result
    
    def get_command_by_id(self, command_id: int) -> Dict[str, Any]:
        """通过ID获取命令详情"""
        conn = sqlite3.connect(self.command_db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM commands WHERE id = ?', (command_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                'id': row[0],
                'command': row[1],
                'description': row[2],
                'permission': row[3],
                'android_versions': row[4],
                'category': row[5],
                'requires_file': bool(row[6]),
                'file_type': row[7],
                'details': row[8],
                'example': row[9],
                'usage': row[10],
                'is_custom': bool(row[11])
            }
        return None
    
    def import_commands_from_file(self, file_path: str) -> Dict[str, int]:
        """从文件导入命令"""
        if not os.path.exists(file_path):
            return {'success': 0, 'failed': 1, 'error': '文件不存在'}
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 简单解析TXT文件格式
            # 格式示例：
            # command: adb devices
            # description: 列出所有连接的设备
            # permission: user
            # android_versions: all
            # category: 设备管理
            # requires_file: false
            # details: 显示所有通过USB或网络连接的Android设备
            # example: adb devices
            # usage: adb devices
            
            commands = []
            current_cmd = {}
            lines = content.strip().split('\n')
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                    
                if line.startswith('command:'):
                    if current_cmd:
                        commands.append(current_cmd)
                        current_cmd = {}
                    current_cmd['command'] = line.split(':', 1)[1].strip()
                elif ':' in line:
                    key, value = line.split(':', 1)
                    key = key.strip().lower()
                    value = value.strip()
                    if key == 'requires_file':
                        current_cmd[key] = value.lower() == 'true'
                    elif key in ['permission', 'android_versions', 'category', 'details', 'example', 'usage', 'file_type']:
                        current_cmd[key] = value
            
            if current_cmd:
                commands.append(current_cmd)
            
            # 添加命令到数据库
            success_count = 0
            failed_count = 0
            
            for cmd in commands:
                # 验证必要字段
                required_fields = ['command', 'description', 'permission', 'android_versions', 'category', 'details', 'example', 'usage']
                if all(field in cmd for field in required_fields):
                    cmd.setdefault('requires_file', False)
                    cmd.setdefault('file_type', None)
                    cmd['is_custom'] = True
                    if self.add_command(cmd):
                        success_count += 1
                    else:
                        failed_count += 1
                else:
                    failed_count += 1
            
            return {'success': success_count, 'failed': failed_count, 'error': None}
            
        except Exception as e:
            return {'success': 0, 'failed': 1, 'error': str(e)}
    
    def export_commands_to_file(self, file_path: str, include_custom_only: bool = False) -> bool:
        """导出命令到文件"""
        try:
            conn = sqlite3.connect(self.command_db_path)
            cursor = conn.cursor()
            
            if include_custom_only:
                cursor.execute('SELECT * FROM commands WHERE is_custom = 1 ORDER BY category')
            else:
                cursor.execute('SELECT * FROM commands ORDER BY category')
            
            rows = cursor.fetchall()
            conn.close()
            
            # 按分类组织命令
            commands_by_category = {}
            for row in rows:
                cmd_dict = {
                    'command': row[1],
                    'description': row[2],
                    'permission': row[3],
                    'android_versions': row[4],
                    'category': row[5],
                    'requires_file': bool(row[6]),
                    'file_type': row[7],
                    'details': row[8],
                    'example': row[9],
                    'usage': row[10]
                }
                
                if row[5] not in commands_by_category:
                    commands_by_category[row[5]] = []
                commands_by_category[row[5]].append(cmd_dict)
            
            # 写入YAML文件
            with open(file_path, 'w', encoding='utf-8') as f:
                yaml.dump(commands_by_category, f, default_flow_style=False, allow_unicode=True)
            
            return True
        except Exception as e:
            print(f"导出命令失败: {e}")
            return False
