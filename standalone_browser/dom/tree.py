"""Utility functions for DOM tree manipulation."""

from typing import List, Any


def tree_to_list(tree: Any, list: List[Any]) -> List[Any]:
    """
    Flatten a DOM tree into a list.
    
    Args:
        tree: Root node of the tree
        list: List to append nodes to
        
    Returns:
        The flattened list
    """
    list.append(tree)
    for child in tree.children:
        tree_to_list(child, list)
    return list


def add_parent_pointers(nodes: Any):
    """
    Ensure all nodes have proper parent pointers.
    
    Args:
        nodes: Root node of the tree
    """
    for child in nodes.children:
        child.parent = nodes
        add_parent_pointers(child)
