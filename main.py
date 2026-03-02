import math
import re
import itertools
import copy
import functools
from concurrent.futures import ProcessPoolExecutor

DISK_BLOCK_SIZE=4096
MEMORY_BLOCKS = 50 

class Catalog:

    def __init__(self):
        self.catalog={}

    def add_table(self,table_name,rows):

        if not isinstance(rows,int) or rows<0:
            print(f"Error: No of rows should be positive ")

        if table_name in self.catalog:
            print(f"Overwritting catalog data for {table_name}")
        
        self.catalog[table_name]={
            "rows":rows,
            "columns":{},
            "PI":{},
            "SI":{}
        }
        print(f"Added table: {table_name}")
    
    def get_catalog(self):
        return self.catalog
    
    def get_schema(self):
        schema = {}
        for table_name, table_data in self.catalog.items():
            columns = list(table_data.get("columns", {}).keys())
            schema[table_name] = columns
        return schema

    def add_PI_data(self,table_name,attr_name,height):
        key_data={"attr":attr_name}
        key_data["height"]=height
        self.catalog[table_name]["PI"]=key_data
        print(f"Added key_data for attribute {attr_name } in table {table_name}")

    def add_SI_data(self,table_name,attr_name,height):
        key_data={"height":height}
        self.catalog[table_name]["SI"][attr_name]=key_data
        print(f"Added key_data for attribute {attr_name } in table {table_name}")

    def add_column(self,table_name,column_name,distinct,min_val,max_val,size):
        if table_name not in self.catalog:
            print(f"Error : Cannot add column: {column_name} as {table_name} not exist")
            return
        
        table_rows=self.catalog[table_name]["rows"]
        if not isinstance(distinct,int) or distinct<0 or distinct>table_rows:
            print(f" Distinct count for '{table_name}.{column_name}' is not Valid")

        column_data={"distinct":distinct}
        if min_val is not None:
            column_data["min"] = min_val
        if max_val is not None:
            column_data["max"] = max_val
        column_data["size"]=size

        self.catalog[table_name]["columns"][column_name]=column_data
        print(f"Added column: {column_name} in table: {table_name}")

    def get_table_data(self,table_name):
        return self.catalog.get(table_name)
    
    def get_column_data(self,table_name,column_name):
        table=self.get_table_data(table_name)
        if table and "columns" in table and  column_name in table["columns"]:
            return table["columns"][column_name]
        return None
    
    def find_table(self,column_name):
        found_table=[]
        for table_name,table_data in self.catalog.items():
            if "columns" in table_data and column_name in table_data["columns"]:
                found_table.append(table_name)
        return found_table



class operator:
    def __str__(self):
        raise NotImplementedError

    def __eq__(self, other):
        return isinstance(other, self.__class__) and self.__dict__ == other.__dict__

    def __hash__(self):
        return hash(tuple(sorted(self.__dict__.items())))
    
    def __deepcopy__(self, memo):
        cls = self.__class__
        result = cls.__new__(cls)
        memo[id(self)] = result
        for k, v in self.__dict__.items():
            setattr(result, k, copy.deepcopy(v, memo))
        return result
    
class relation(operator):
    def __init__(self,name):
        self.name=name

    def __str__(self):
        return self.name

    def __hash__(self):
        return hash(self.name)
        
    def __eq__(self, other):
        return isinstance(other, relation) and self.name == other.name
    
class ConditionNode(operator):
    pass

class Comparison(ConditionNode):
    def __init__(self, column, op, value):
        self.column = column 
        self.op = op
        self.value = value
    
    def __str__(self):
        return f"{self.column} {self.op} {self.value}"
    
    def __hash__(self):
        return hash((self.column, self.op, self.value))
    
class logical_and(ConditionNode):
    def __init__(self, left, right):
        self.left = left
        self.right = right
        
    def __str__(self):
        return f"({self.left} AND {self.right})"
    
    def __hash__(self):
        return hash((self.left, self.right))

class logical_or(ConditionNode):
    def __init__(self, left, right):
        self.left = left
        self.right = right

    def __str__(self):
        return f"({self.left} OR {self.right})"
    
    def __hash__(self):
        return hash((self.left, self.right))

class selection(operator):
    def __init__(self,condition:ConditionNode,child):
        self.condition=condition
        self.child=child

    def __str__(self):
        return f"σ[{self.condition}]({self.child})"
    
    def __hash__(self):
        return hash((self.condition, self.child))

class projection(operator):
    def __init__(self,attributes,child):
        self.attributes=tuple(sorted(attributes)) 
        self.child=child
    
    def __str__(self):
        attr_str = ", ".join(self.attributes)
        return f"π[{attr_str}]({self.child})"
    
    def __hash__(self):
        # Custom hash for tuple properties
        return hash((self.child, self.attributes))

class join(operator):
    def __init__(self,left,right,condition):
        self.left=left
        self.right=right
        self.condition=condition
    def __str__(self):
        if self.condition=="NATURAL":
            return f"({self.left} ⋈ {self.right})"
        if self.condition:
            return f"({self.left} ⋈[{self.condition[0]}{self.condition[1]}{self.condition[2]}] {self.right})"
        return f"({self.left} x {self.right})"
    
    def __hash__(self):
        return hash((self.left, self.right, self.condition))

def find_top_level_split(qs: str, operator_symbol: str):
    
    level = 0
    for i in range(len(qs) - 1, -1, -1):
        if qs[i] == ')': level += 1
        elif qs[i] == '(': level -= 1
        
        if level == 0 and qs[i:].startswith(operator_symbol):
            left_part = qs[:i].strip()
            
            if operator_symbol == " ⋈":
                cond_start = i + len(operator_symbol)
                if qs[cond_start:].startswith('['):
                    cond_level = 0
                    for j in range(cond_start + 1, len(qs)):
                        if qs[j] == '[': cond_level += 1
                        elif qs[j] == ']':
                            if cond_level == 0:
                                condition_part = qs[cond_start+1 : j].strip()
                                right_part = qs[j+1:].strip()
                                return (left_part, right_part, condition_part)
                            else:
                                cond_level -= 1
        
                    raise ValueError("Mismatched brackets in join condition")

                else:
                    right_part = qs[i + len(operator_symbol):].strip()
                    return (left_part, right_part, "NATURAL")

            
            right_part = qs[i + len(operator_symbol):].strip()
            return (left_part, right_part, None)
    
    return None 

def parse_simple_comparison(comp_str: str) -> Comparison:
   
    m = re.match(r"^\s*([\w\.]+)\s*([=><!]+)\s*(.*?)\s*$", comp_str.strip())
    if m:
        col, op, val = m.group(1), m.group(2), m.group(3)
        
        if (val.startswith("'") and val.endswith("'")) or \
           (val.startswith('"') and val.endswith('"')):
            val = val[1:-1]
        
        return Comparison(col, op, val)
        
    raise ValueError(f"Invalid comparison string format: {comp_str}")

def parse_condition_string(cond_str) -> ConditionNode:

    or_parts = re.split(r'\s+OR\s+', cond_str, flags=re.IGNORECASE)
    final_or_node = None
    
    for or_part in or_parts:
        and_parts = re.split(r'\s+AND\s+', or_part, flags=re.IGNORECASE)
        final_and_node = None
        
        for and_part in and_parts:
            comp_node = parse_simple_comparison(and_part)
            
            if final_and_node is None:
                final_and_node = comp_node
            else:
                final_and_node = logical_and(final_and_node, comp_node)
        
        if final_or_node is None:
            final_or_node = final_and_node
        else:
            final_or_node = logical_or(final_or_node, final_and_node)
            
    return final_or_node

def parse_query(query_string):

    query_string=query_string.strip()

    project = re.match(r"π\[(.*?)\]\((.*)\)", query_string)
    if project:
        attributes=[attr.strip() for attr in project.group(1).split(",")]
        child=project.group(2).strip()
        return projection(attributes,parse_query(child))
    
    select = re.match(r"σ\[(.*?)\]\((.*)\)", query_string)
    if select:
        condition = select.group(1).strip()
        child_str = select.group(2)
        condition_node = parse_condition_string(condition)
        return selection(condition_node,parse_query(child_str))
    
    if query_string.startswith('(') and query_string.endswith(')'):
        outer_parentheses = True
        level = 0
        for i in range(len(query_string) - 1):
            if query_string[i] == '(': level += 1
            elif query_string[i] == ')': level -= 1
            if level == 0 and i < len(query_string) - 2:
                outer_parentheses = False
                break
        if outer_parentheses:
            return parse_query(query_string[1:-1])

    split_result = find_top_level_split(query_string, " ⋈")
    if split_result:
        left, right, condition_str = split_result

        if condition_str == "NATURAL":
            return join(parse_query(left), parse_query(right), "NATURAL")

        m = re.match(r"^\s*([\w\.]+)\s*([=><!]+)\s*([\w\.]+)\s*$", condition_str)
        if m:
            condition = (m.group(1), m.group(2), m.group(3))
        else:
            raise ValueError(f"Invalid join condition: {condition_str}")
        return join(parse_query(left), parse_query(right), condition)

    split_result_lower = find_top_level_split(query_string, " x ")
    if split_result_lower:
        left, right, _ = split_result_lower
        return join(parse_query(left), parse_query(right), None)
        
    split_result_upper = find_top_level_split(query_string, " X ")
    if split_result_upper:
        left, right, _ = split_result_upper
        return join(parse_query(left), parse_query(right), None)
    
    return relation(query_string)

def print_tree(node, indent="", last=True):
    
    prefix = indent + ("└── " if last else "├── ")
    indent_str = indent + ("    " if last else "│   ")
    output = ""

    if isinstance(node, projection):
        output += prefix + f"Projection [ {', '.join(node.attributes)} ]\n"
        output += print_tree(node.child, indent_str, True)

    elif isinstance(node, selection):
        output += prefix + f"Selection [ {node.condition} ]\n"
        output += print_tree(node.child, indent_str, True)

    elif isinstance(node, join):
        if node.condition == "NATURAL":
            condition_str = "⋈ [NATURAL]"
        elif node.condition is None:
            condition_str = "⨯ (Cartesian)"
        else:
            l_col, op, r_col = node.condition
            condition_str = f"⋈ [{l_col} {op} {r_col}]"
        
        output += prefix + f"Join [ {condition_str} ]\n"
        output += print_tree(node.left, indent_str, False)
        output += print_tree(node.right, indent_str, True)

    elif isinstance(node, relation):
        output += prefix + f"Relation [ {node.name} ]\n"
    
    elif isinstance(node, Comparison):
        output += prefix + f"Comp [ {node} ]\n"

    elif isinstance(node, (logical_and, logical_or)):
        op_str = "AND" if isinstance(node, logical_and) else "OR"
        output += prefix + f"Logic [ {op_str} ]\n"
        output += print_tree(node.left, indent_str, False)
        output += print_tree(node.right, indent_str, True)

    else:
        output += prefix + f"Unknown Node [ {type(node)} ]\n"

    return output

def columns_from_condition(node: ConditionNode) -> set:
    if isinstance(node, Comparison):
        return {node.column}
    
    if isinstance(node, (logical_and, logical_or)):
        left_cols = columns_from_condition(node.left)
        right_cols = columns_from_condition(node.right)
        return left_cols.union(right_cols)
        
    return set()

def validate_query(node,schema) -> set:
    if isinstance(node,relation):
        if node.name not in schema:
            raise ValueError(f"Error: Relation '{node.name}' not found in datbase schema")
        return {f"{node.name}.{col}" for col in schema[node.name]}
    
    if isinstance(node,selection):
        child_schema=validate_query(node.child,schema)
        attrs_in_condition=columns_from_condition(node.condition)
        for attr in attrs_in_condition:
            if attr not in child_schema:
                raise ValueError(f"Error: '{attr}' in selction condition '{node.condition}' not found. Available attr are '{list(child_schema)}' ")
        return child_schema
        
    if isinstance(node,projection):
        child_schema=validate_query(node.child,schema)
        projected_attrs = set(node.attributes)
        if not projected_attrs.issubset(child_schema):
            missing = projected_attrs - child_schema
            raise ValueError(
                f"Error: Column(s) {list(missing)} in SELECT not available. "
                f"Available columns: {list(child_schema)}"
            )
            
        return projected_attrs
    
    if isinstance(node,join):
        left_child_schema=validate_query(node.left,schema)
        right_child_schema=validate_query(node.right,schema)

        if node.condition == "NATURAL":
            
            left_attr = {col.split('.')[-1] for col in left_child_schema}
            right_attr = {col.split('.')[-1] for col in right_child_schema}
            common_attr = left_attr.intersection(right_attr)

            if len(common_attr) == 0:
                node.condition = None 
            elif len(common_attr) == 1:
                common_col = common_attr.pop()
                    
                l_col_full = next(col for col in left_child_schema if col.endswith(f".{common_col}"))
                r_col_full = next(col for col in right_child_schema if col.endswith(f".{common_col}"))
                    
                node.condition = (l_col_full, '=', r_col_full)
            else:
                raise ValueError(
                    f"Error: Ambiguous natural join. "
                    f"Multiple common columns found: {list(common_attr)}. "
                    f"Please use an explicit join condition."
                    )

        elif node.condition:
            l_col, op, r_col = node.condition
            
            if l_col not in left_child_schema:
                
                if l_col in right_child_schema and r_col in left_child_schema:
                     print(f"Info: Swapping join columns for validation: {l_col} <-> {r_col}")
                     l_col, r_col = r_col, l_col 
                     node.condition = (l_col, op, r_col) 
                else:
                    raise ValueError(
                        f"Error: Join column '{l_col}' not in left child's schema. "
                        f"Available: {list(left_child_schema)}"
                    )
            
            if r_col not in right_child_schema:
                raise ValueError(
                    f"Error: Join column '{r_col}' not in right child's schema. "
                    f"Available: {list(right_child_schema)}"
                )

        return left_child_schema.union(right_child_schema)
    
def find_join_keys(node, schema) -> set:
    if not isinstance(node, join):
        return set()
    
    keys = set()
    if node.condition and node.condition != "NATURAL":
        l_col, op, r_col = node.condition
        keys.add(l_col.split('.')[-1])
        keys.add(r_col.split('.')[-1])
        
    keys.update(find_join_keys(node.left, schema))
    keys.update(find_join_keys(node.right, schema))
    return keys

def find_join_parts(node):
    if not isinstance(node, join) or node.condition is None: 
        return [node]
    parts = []
    parts.extend(find_join_parts(node.left))
    parts.extend(find_join_parts(node.right))
    return parts

def build_join_tree(parts, schema):
    if not parts: return None
    if len(parts) == 1: return parts[0]
    
    tree = parts[0]
    for i in range(1, len(parts)):
        tree = join(tree, parts[i], "NATURAL")
        try:
            validate_query(tree, schema)
        except ValueError as e:
            return None
    return tree

def replace_join_root(node, new_join_tree):
    if isinstance(node, join) and node.condition is not None:
        return new_join_tree
    if hasattr(node, 'child'):
        node.child = replace_join_root(node.child, new_join_tree)
    return node

def find_top_join(node):
    if isinstance(node, join) and node.condition is not None:
        return node
    if hasattr(node, 'child'):
        return find_top_join(node.child)
    return None

def generate_join_permutations(query, schema):
    join_root = find_top_join(query)
    if not join_root:
        return [query]

    join_parts = find_join_parts(join_root)
    if len(join_parts) < 2:
        return [query]

    all_join_orders = list(itertools.permutations(join_parts))
    possible_plans = set()

    for order in all_join_orders:
        new_join_tree = build_join_tree(list(order), schema)
        if new_join_tree is None:
            continue
            
        temp_shell = copy.deepcopy(query)
        new_plan = replace_join_root(temp_shell, new_join_tree)
        
        try:
            validate_query(new_plan, schema)
            possible_plans.add(new_plan)
        except ValueError:
            pass
            
    return list(possible_plans)

def apply_heuristic_optimizations(node, schema) -> set:

    if isinstance(node, relation):
        return {node}
        
    generated_plans = set()

    if hasattr(node, 'child'):
        child_plans = apply_heuristic_optimizations(node.child, schema)
        
        for child_plan in child_plans:
            new_plan = copy.deepcopy(node)
            new_plan.child = child_plan
            generated_plans.add(new_plan)
            
            if isinstance(new_plan, selection) and isinstance(child_plan, join):
                condition_attrs = columns_from_condition(new_plan.condition)
                
                try:
                    left_schema = validate_query(child_plan.left, schema)
                    if condition_attrs.issubset(left_schema):
                        new_selection = selection(new_plan.condition,child_plan.left)
                        pushed_plans_left = apply_heuristic_optimizations(new_selection, schema)
                        for sub_plan in pushed_plans_left:
                            generated_plans.add(join(sub_plan, child_plan.right, child_plan.condition))
                except ValueError: pass 

                try:
                    right_schema = validate_query(child_plan.right, schema)
                    if condition_attrs.issubset(right_schema):
                        new_selection = selection(new_plan.condition,child_plan.right)
                        pushed_plans_right = apply_heuristic_optimizations(new_selection, schema)
                        for sub_plan in pushed_plans_right:
                            generated_plans.add(join(child_plan.left, sub_plan, child_plan.condition))
                except ValueError: pass 

            if isinstance(new_plan, projection) and isinstance(child_plan, join):
                projected_attrs = set(new_plan.attributes)
                join_condition_attrs_fq = find_join_keys(child_plan, schema)
                
                full_schema = validate_query(child_plan, schema)
                join_condition_attrs = {
                    fq_name for fq_name in full_schema 
                    if fq_name.split('.')[-1] in join_condition_attrs_fq
                }

                attrs_needed = projected_attrs.union(join_condition_attrs)

                try:
                    left_schema = validate_query(child_plan.left, schema)
                    attrs_for_left = attrs_needed.intersection(left_schema)
                    new_left_proj = projection( list(attrs_for_left),child_plan.left)

                    right_schema = validate_query(child_plan.right, schema)
                    attrs_for_right = attrs_needed.intersection(right_schema)
                    new_right_proj = projection( list(attrs_for_right),child_plan.right)

                    pushed_plans_left = apply_heuristic_optimizations(new_left_proj, schema)
                    pushed_plans_right = apply_heuristic_optimizations(new_right_proj, schema)

                    for l_plan in pushed_plans_left:
                        for r_plan in pushed_plans_right:
                            new_join = join(l_plan, r_plan, child_plan.condition)
                            final_proj = projection( new_plan.attributes,new_join)
                            generated_plans.add(final_proj)
                except ValueError: pass 

    elif isinstance(node, join):
        left_plans = apply_heuristic_optimizations(node.left, schema)
        right_plans = apply_heuristic_optimizations(node.right, schema)
        for l_plan in left_plans:
            for r_plan in right_plans:
                generated_plans.add(join(l_plan, r_plan, node.condition))

    return generated_plans

def optimize_query(query_string, schema):

    initial_plan = parse_query(query_string)

    try:
        validate_query(initial_plan, schema)
    except ValueError as e:
        raise ValueError(f"Initial query failed validation: {e}")

    heuristic_plans = apply_heuristic_optimizations(initial_plan, schema)
    
    final_plans = set()
    for i, plan in enumerate(heuristic_plans):
        join_permutations = generate_join_permutations(plan, schema)
        final_plans.update(join_permutations)
    
    return list(final_plans)

def score_plan(plan):
    return score_node_recursive(plan, 1)

def score_node_recursive(node, depth):
    if isinstance(node, relation): return 0
    score = 0
    if isinstance(node, selection): score += depth
    elif isinstance(node, projection): score += depth
    if hasattr(node, 'child'): score += score_node_recursive(node.child, depth + 1)
    if hasattr(node, 'left'):
        score += score_node_recursive(node.left, depth + 1)
        score += score_node_recursive(node.right, depth + 1)
    return score

def optimized_plan(final_plans):
    scored_plan=[(score_plan(p),p) for p in final_plans]
    max_score=max(scored_plan,key=lambda item:item[0])[0]
    best_plans=[p for score,p in scored_plan if score==max_score]
    return best_plans


def condition_selectivity(node: ConditionNode,catalog):
    if isinstance(node, Comparison):
        table_name, col_name = node.column.split('.')
        n=int((catalog.get_table_data(table_name))["rows"])
        x= int((catalog.get_column_data(table_name,col_name))["distinct"])
        mini=int((catalog.get_column_data(table_name,col_name))["min"])
        maxi=int((catalog.get_column_data(table_name,col_name))["max"])
        print(mini)
        print(maxi)
        val=int(node.value)
        if node.op == '=':
            return float(1/x)
        elif node.op == '<':
            return float((val-mini)/max((maxi-mini),1))
        elif node.op == '>':
            return float((maxi-val)/max((maxi-mini),1))
    
    if isinstance(node, logical_and):
        return condition_selectivity(node.left,catalog) * condition_selectivity(node.right,catalog)
    if isinstance(node, logical_or):
        sel_left = condition_selectivity(node.left,catalog)
        sel_right = condition_selectivity(node.right,catalog)
        return (sel_left + sel_right) - (sel_left * sel_right)
    
    return 1

def get_size(node,catalog):
    if isinstance(node,relation):
        return (catalog.get_table_data(node.name))['rows']
    
    if isinstance(node,projection):
        child_size=get_size(node.child,catalog)
        d_max=1
        for attr in node.attributes:
            parts=attr.strip()
            parts = attr.split(".")
            x= int((catalog.get_column_data(parts[0],parts[1]))['distinct'])
            d_max=d_max*x
        return min(child_size,d_max)
    
    if isinstance(node,selection):
        child_size=get_size(node.child,catalog)
        selectivity = condition_selectivity(node.condition,catalog)
        return max(1,math.ceil(selectivity*child_size))
    
    if isinstance(node,join):
        left_size = get_size(node.left,catalog)
        right_size = get_size(node.right,catalog)
        if node.condition  and node.condition != "NATURAL":
            l_col, _, r_col = node.condition
            l_table, l_col_name = l_col.split('.')
            r_table, r_col_name = r_col.split('.')
            l_dis = int((catalog.get_column_data(l_table,l_col_name))["distinct"])
            r_dis = int((catalog.get_column_data(r_table,r_col_name))["distinct"])
            denominator=max(1,l_dis,r_dis)
            return max(1, math.ceil((left_size * right_size) / denominator))
        return max(1, left_size * right_size)

def is_key_avilabe(table_name, col_name, catalog):
    data = catalog.get_table_data(table_name)
    if data["PI"] and data["PI"].get("attr") == col_name:
        return ("PI", data["PI"]["height"])
    if col_name in data["SI"]:
        return ("SI", data["SI"][col_name]["height"])
    return (None, 0)

def is_distinct(table_name,col_name,catalog):
    row=(catalog.get_table_data(table_name))["rows"]
    distinct=(catalog.get_column_data(table_name,col_name))["distinct"]
    if row/distinct==1:
        return True
    else:
        return False

def get_record_size(node,catalog):
    record_size=0
    if isinstance(node,relation):
        data=catalog.get_table_data(node.name)
        for col in data["columns"]:
            record_size+=catalog.get_column_data(node.name,col)['size']
        return record_size
    
    elif isinstance(node,projection):
        for attr in node.attributes:
            parts=attr.strip()
            parts = attr.split(".")
            record_size+=int((catalog.get_column_data(parts[0],parts[1]))['size'])
        return record_size
    
    elif isinstance(node,selection):
        return get_record_size(node.child,catalog)
    
    elif isinstance(node,join):
        left_rs=get_record_size(node.left,catalog)
        right_rs=get_record_size(node.right,catalog)
        return left_rs+right_rs
        
def helper_cost(node,child_size,record_size,catalog):
    if isinstance(node,Comparison):
        table_name, col_name = node.column.split('.')
        key,height=is_key_avilabe(table_name,col_name,catalog) 
        if key=="PI":
            if is_distinct(table_name,col_name,catalog):
                return height+1 ,True
            else:
                selectivity=condition_selectivity(node,catalog)
                fr=DISK_BLOCK_SIZE//record_size
                b=math.ceil((child_size*selectivity)/fr)
                return height+b ,True
                
        elif key=='SI':
            if is_distinct(table_name,col_name,catalog):
                return height+1,True
            else:
                fr=DISK_BLOCK_SIZE//record_size
                b=math.ceil((child_size)/fr)
                return min(height+child_size,b),True
            
        elif key==None:
            fr=DISK_BLOCK_SIZE//record_size
            b=math.ceil((child_size)/fr)
            return b,False
    
    elif isinstance(node, logical_and):
        l_cost,l_key=helper_cost(node.left,child_size,record_size,catalog)
        r_cost,r_key=helper_cost(node.right,child_size,record_size,catalog)
        if l_key or r_key:
            if l_key:
                child_size*=condition_selectivity(node.left,catalog)
                new_r_cost,_=helper_cost(node.right,child_size,record_size,catalog)
                return l_cost+new_r_cost,False
            elif r_key:
                child_size*=condition_selectivity(node.right,catalog)
                new_l_cost,_=helper_cost(node.left,child_size,record_size,catalog)
                return r_cost+new_l_cost,False
        else:
            fr=DISK_BLOCK_SIZE//record_size
            b=math.ceil((child_size)/fr)
            return b,False


    elif isinstance(node, logical_or):
        l_cost,l_key=helper_cost(node.left,child_size,record_size,catalog)
        r_cost,r_key=helper_cost(node.right,child_size,record_size,catalog)
        if l_key and r_key:
            return l_cost+r_cost,False
        else:
            fr=DISK_BLOCK_SIZE//record_size
            b=math.ceil((child_size)/fr)
            return b,False

def get_cost(node,catalog_obj):
    
    if isinstance(node,relation):
        record_size=get_record_size(node,catalog_obj)
        fr=DISK_BLOCK_SIZE//record_size
        data=catalog_obj.get_table_data(node.name)
        nr=data["rows"]
        br=math.ceil(nr/fr)
        return br
    
    elif isinstance(node,selection):
        record_size=get_record_size(node.child,catalog_obj)
        child_size=get_size(node.child,catalog_obj)
        cost, _ = helper_cost(node.condition, child_size, record_size, catalog_obj)
        return cost
    
    elif isinstance(node,projection):
        child_size=get_size(node.child,catalog_obj)
        record_size=get_record_size(node.child,catalog_obj)
        fr=DISK_BLOCK_SIZE//record_size
        b=math.ceil((child_size)/fr)
        if(b<MEMORY_BLOCKS):
            return b
        else:
            return ((math.ceil(math.log((math.ceil(b/MEMORY_BLOCKS)),MEMORY_BLOCKS-1))*2)+1)*b
        
    elif isinstance(node,join):
        l_size=get_size(node.left,catalog_obj)
        r_size=get_size(node.right,catalog_obj)
        record_size=get_record_size(node.left,catalog_obj)
        fr=DISK_BLOCK_SIZE//record_size
        bl=math.ceil((l_size)/fr)
        record_size=get_record_size(node.right,catalog_obj)
        fr=DISK_BLOCK_SIZE//record_size
        br=math.ceil((r_size)/fr)
        sort_l=((math.ceil(math.log((math.ceil(bl/MEMORY_BLOCKS)),MEMORY_BLOCKS-1))*2)+2)*bl
        sort_R=((math.ceil(math.log((math.ceil(br/MEMORY_BLOCKS)),MEMORY_BLOCKS-1))*2)+2)*br
        return sort_l+sort_R+br+bl
        
def find_best_plan(list_plan,catalog):
    cost_func = functools.partial(get_cost, catalog_obj=catalog)
    scored_plan=[]
    with ProcessPoolExecutor() as executor:
        try:
            costs = executor.map(cost_func, list_plan)
            print(costs)
            scored_plan = list(zip(costs, list_plan))
        except Exception as e:
            print(f"Error during parallel execution: {e}")
            for p in list_plan:
                try:
                    cost = cost_func(p) # Call the partial function serially
                    scored_plan.append((cost, p))
                except Exception as e_serial:
                    print(f"Warning: Could not cost plan: {p}. Error: {e_serial}")
    
    min_cost, best_plan = min(scored_plan, key=lambda item: item[0])
    return best_plan, min_cost

def build_catalog():
    catalog =Catalog()
    catalog.add_table("Students",10000)
    catalog.add_column("Students","sname",1000,1,9000,20)
    catalog.add_column("Students","sid",10000,1,10000,4)
    catalog.add_column("Students","age",10,21,30,4)
    catalog.add_column("Students","major",10,1,10,20)

    catalog.add_table("Courses",100)
    catalog.add_column("Courses","cid",100,1,100,4)
    catalog.add_column("Courses","cname",100,1,100,20)
    catalog.add_column("Courses","dept",6,1,6,20)

    catalog.add_table("Takes",30000)
    catalog.add_column("Takes","cid",100,1,100,4)
    catalog.add_column("Takes","sid",10000,1,10000,4)
    catalog.add_column("Takes","grade",10,1,10,4)

    catalog.add_PI_data("Students","sid",3)
    catalog.add_SI_data("Students","age",4)
    catalog.add_SI_data("Students","major",4)
    return catalog

def main():
    catalog=build_catalog()

    query_str = "π[Students.sname](σ[Students.age > 20](Students ⋈ Takes ⋈ Courses))"
    final_plan=optimize_query(query_str,catalog.get_schema())
    print(f"No of query execution plan before heruistics - {len(final_plan)}")
    all_plans=optimized_plan(final_plan)
        
    print(f"No of query execution plan after heruistics - {len(all_plans)} \n")

    best_plan, best_cost = find_best_plan(all_plans, catalog)

    print(f"Cost of best plan is {best_cost} and best QEP is - ")
    print_tree(best_plan)

if __name__ == "__main__":
    main()
