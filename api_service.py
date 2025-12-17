import requests
import json
import os
import time
from dotenv import load_dotenv
from typing import Dict, Any, Optional

# Load environment variables from .env file
load_dotenv()

class APIService:
    def __init__(self, config: Dict[str, Any]):
        # Priority: Environment variables > config file
        self.api_key = os.getenv('TURING_API_KEY', config['api']['key'])
        self.base_url = os.getenv('TURING_API_BASE', config['api']['base_url'])
        
        print(f"DEBUG: base_url = {self.base_url}")
        
        # Set the correct endpoint based on API provider
        if self.base_url.startswith('https://live-turing.cn.llm.tcljd.com'):
            # Turing API specific configuration
            self.headers = {
                'Authorization': f'Bearer {self.api_key}',
                'Content-Type': 'application/json'
            }
            self.completions_endpoint = f'{self.base_url}/chat/completions'
        else:
            # Default to OpenAI API format
            self.headers = {
                'Authorization': f'Bearer {self.api_key}',
                'Content-Type': 'application/json'
            }
            self.completions_endpoint = f'{self.base_url}/chat/completions'
        
        print(f"DEBUG: completions_endpoint = {self.completions_endpoint}")
        
        # 添加超时设置
        self.timeout = 30  # 30秒超时
    
    def update_api_key(self, new_key: str):
        """更新API密钥"""
        self.api_key = new_key
        self.headers['Authorization'] = f'Bearer {self.api_key}'
    
    def search_adb_command(self, query: str) -> Dict[str, Any]:
        """搜索ADB命令"""
        try:
            messages = [
                {
                    "role": "system",
                    "content": "你是一个ADB命令专家。请根据用户的查询提供相关的ADB命令信息。只需要返回ADB命令本身和详细用法，不要包含其他内容。如果查询与ADB命令无关，请返回'无相关ADB命令'。"
                },
                {
                    "role": "user",
                    "content": f"请提供与'{query}'相关的ADB命令，包括命令格式、详细用法、示例和说明。"
                }
            ]
            
            payload = {
                "model": "gpt-3.5-turbo",
                "messages": messages,
                "max_tokens": 500,
                "temperature": 0.7
            }
            
            print(f"DEBUG: 发送API请求到: {self.completions_endpoint}")
            print(f"DEBUG: 请求体: {json.dumps(payload)[:100]}...")
            response = requests.post(self.completions_endpoint, headers=self.headers, data=json.dumps(payload), timeout=self.timeout)
            print(f"DEBUG: API响应状态: {response.status_code}")
            print(f"DEBUG: API响应内容: {response.text[:200]}...")
            response.raise_for_status()
            
            result = response.json()
            content = result['choices'][0]['message']['content'].strip()
            
            # 提取命令信息
            return self._parse_api_response(content)
            
        except requests.exceptions.Timeout:
            return {
                'success': False,
                'error': 'API请求超时，请检查网络连接或稍后重试。',
                'commands': []
            }
        except requests.exceptions.ConnectionError:
            return {
                'success': False,
                'error': 'API连接失败，请检查网络连接或防火墙设置。',
                'commands': []
            }
        except requests.exceptions.RequestException as e:
            return {
                'success': False,
                'error': f'API请求失败: {str(e)}',
                'commands': []
            }
        except Exception as e:
            return {
                'success': False,
                'error': f'处理API响应失败: {str(e)}',
                'commands': []
            }
    
    def generate_command_details(self, command: str) -> Dict[str, Any]:
        """生成命令的详细信息，带重试机制"""
        max_retries = 3
        base_delay = 2  # 基础延迟时间(秒)
        
        for retry in range(max_retries):
            try:
                messages = [
                    {
                        "role": "system",
                        "content": "你是一个ADB命令专家。请为用户提供ADB命令的详细信息，包括命令格式、功能描述、权限要求、Android版本要求、使用示例和详细说明。请按照指定的JSON格式返回结果，不要包含任何其他内容。"
                    },
                    {
                        "role": "user",
                        "content": f"请提供ADB命令'{command}'的详细信息，包括：\n1. 命令格式（usage）\n2. 功能描述（description）\n3. 权限要求（permission: user或root）\n4. Android版本要求（android_versions: all或具体版本）\n5. 分类（category: 根据功能分类，如设备管理、应用管理等）\n6. 是否需要文件选择（requires_file: true或false）\n7. 文件类型（file_type: 如果requires_file为true，指定文件类型，否则为null）\n8. 详细说明（details: 详细介绍命令的使用方法和注意事项）\n9. 使用示例（example: 命令的使用示例）\n\n请严格按照以下JSON格式返回，不要添加任何额外内容：\n{{\n  \"command\": \"adb command\",\n  \"description\": \"功能描述\",\n  \"permission\": \"user|root\",\n  \"android_versions\": \"all|版本范围\",\n  \"category\": \"分类名称\",\n  \"requires_file\": true|false,\n  \"file_type\": \"文件类型|null\",\n  \"details\": \"详细说明\",\n  \"example\": \"使用示例\",\n  \"usage\": \"命令格式\"\n}}\n"
                    }
                ]
                
                payload = {
                    "model": "gpt-3.5-turbo",
                    "messages": messages,
                    "max_tokens": 800,
                    "temperature": 0.7
                }
                
                response = requests.post(self.completions_endpoint, headers=self.headers, data=json.dumps(payload), timeout=self.timeout)
                
                # 检查是否是429 Too Many Requests错误
                if response.status_code == 429:
                    if retry < max_retries - 1:
                        delay = base_delay * (2 ** retry)
                        print(f"  ⏸️ API请求过于频繁，第{retry+1}次重试，暂停{delay}秒...")
                        time.sleep(delay)
                        continue
                    else:
                        return {
                            'success': False,
                            'error': 'API请求失败: 429 Too Many Requests，已达到最大重试次数'
                        }
                
                response.raise_for_status()
                
                result = response.json()
                content = result['choices'][0]['message']['content'].strip()
                
                # 解析JSON响应
                command_details = json.loads(content)
                return {
                    'success': True,
                    'command': command_details
                }
                
            except requests.exceptions.Timeout:
                if retry < max_retries - 1:
                    delay = base_delay * (2 ** retry)
                    print(f"  ⏸️ API请求超时，第{retry+1}次重试，暂停{delay}秒...")
                    time.sleep(delay)
                    continue
                return {
                    'success': False,
                    'error': 'API请求超时，请检查网络连接或稍后重试。'
                }
            except requests.exceptions.ConnectionError:
                if retry < max_retries - 1:
                    delay = base_delay * (2 ** retry)
                    print(f"  ⏸️ API连接失败，第{retry+1}次重试，暂停{delay}秒...")
                    time.sleep(delay)
                    continue
                return {
                    'success': False,
                    'error': 'API连接失败，请检查网络连接或防火墙设置。'
                }
            except requests.exceptions.RequestException as e:
                if retry < max_retries - 1 and "429" in str(e):
                    delay = base_delay * (2 ** retry)
                    print(f"  ⏸️ API请求失败(429)，第{retry+1}次重试，暂停{delay}秒...")
                    time.sleep(delay)
                    continue
                return {
                    'success': False,
                    'error': f'API请求失败: {str(e)}'
                }
            except json.JSONDecodeError as e:
                return {
                    'success': False,
                    'error': f'解析API响应失败: {str(e)}',
                    'raw_response': content
                }
            except Exception as e:
                return {
                    'success': False,
                    'error': f'生成命令详情失败: {str(e)}'
                }
    

    
    def _parse_api_response(self, content: str) -> Dict[str, Any]:
        """解析API响应内容"""
        if '无相关ADB命令' in content:
            return {
                'success': True,
                'commands': []
            }
        
        # 简单解析响应内容，提取命令和说明
        commands = []
        lines = content.split('\n')
        current_cmd = {}
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            if line.startswith('adb '):
                if current_cmd:
                    commands.append(current_cmd)
                    current_cmd = {}
                current_cmd['command'] = line
            elif line.startswith('-') or line.startswith('*'):
                # 忽略列表标记
                continue
            elif current_cmd and 'description' not in current_cmd:
                current_cmd['description'] = line
            elif current_cmd:
                current_cmd.setdefault('details', '')
                current_cmd['details'] += line + '\n'
        
        if current_cmd:
            commands.append(current_cmd)
        
        # 为每个命令生成完整信息
        complete_commands = []
        for cmd in commands:
            if 'command' in cmd:
                cmd_details = self.generate_command_details(cmd['command'])
                if cmd_details['success']:
                    complete_commands.append(cmd_details['command'])
        
        return {
            'success': True,
            'commands': complete_commands
        }
