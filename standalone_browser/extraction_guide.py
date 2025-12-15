#!/usr/bin/env python3
"""
Extraction guide for implementing remaining modules.

This script provides guidance on extracting code from lab15.py
into the appropriate standalone browser modules.
"""

EXTRACTION_MAP = {
    "graphics/commands.py": {
        "source": "lab15.py and lab13.py",
        "classes": [
            "PaintCommand",
            "DrawText",
            "DrawRect",
            "DrawRRect",
            "DrawLine",
            "DrawOutline",
            "DrawImage",
            "DrawCompositedLayer",
        ],
        "functions": [],
        "notes": "Base class PaintCommand from lab13, DrawImage from lab15"
    },
    
    "graphics/effects.py": {
        "source": "lab13.py",
        "classes": [
            "VisualEffect",
            "Blend",
            "Transform",
        ],
        "functions": [
            "map_translation",
        ],
        "notes": "Visual effects hierarchy"
    },
    
    "graphics/rendering.py": {
        "source": "lab15.py and lab13.py",
        "classes": [],
        "functions": [
            "paint_tree",
            "paint_visual_effects",
            "paint_outline",
        ],
        "notes": "paint_tree updated in lab15 for iframe support"
    },
    
    "graphics/animations.py": {
        "source": "lab13.py",
        "classes": [
            "NumericAnimation",
        ],
        "functions": [
            "diff_styles",
        ],
        "notes": "CSS animation support"
    },
    
    "graphics/fonts.py": {
        "source": "lab11.py",
        "classes": [],
        "functions": [
            "get_font",
            "linespace",
            "parse_color",
            "parse_blend_mode",
        ],
        "globals": [
            "FONTS",
            "NAMED_COLORS",
        ],
        "notes": "Font management with Skia"
    },
    
    "graphics/compositing.py": {
        "source": "lab13.py",
        "classes": [
            "CompositedLayer",
        ],
        "functions": [
            "local_to_absolute",
            "absolute_bounds_for_obj",
            "absolute_to_local",
        ],
        "notes": "GPU compositing layer management"
    },
    
    "layout/document.py": {
        "source": "lab15.py",
        "classes": [
            "DocumentLayout",
        ],
        "functions": [],
        "notes": "Root layout object with frame support"
    },
    
    "layout/block.py": {
        "source": "lab15.py",
        "classes": [
            "BlockLayout",
        ],
        "functions": [],
        "notes": "Block-level layout with all methods"
    },
    
    "layout/inline.py": {
        "source": "lab15.py",
        "classes": [
            "LineLayout",
            "TextLayout",
        ],
        "functions": [],
        "notes": "Inline layout for text"
    },
    
    "layout/embedded.py": {
        "source": "lab15.py",
        "classes": [
            "EmbedLayout",
            "InputLayout",
            "ImageLayout",
            "IframeLayout",
        ],
        "functions": [],
        "notes": "Embedded content layouts"
    },
    
    "layout/helpers.py": {
        "source": "lab15.py",
        "classes": [],
        "functions": [
            "font",
        ],
        "notes": "Font helper function with zoom support"
    },
    
    "javascript/context.py": {
        "source": "lab15.py",
        "classes": [
            "JSContext",
        ],
        "functions": [],
        "globals": [
            "EVENT_DISPATCH_JS",
            "POST_MESSAGE_DISPATCH_JS",
            "SETTIMEOUT_JS",
            "XHR_ONLOAD_JS",
            "RUNTIME_JS",
        ],
        "notes": "JavaScript execution context with all bindings"
    },
    
    "threading/tasks.py": {
        "source": "lab12.py",
        "classes": [
            "Task",
            "TaskRunner",
            "SingleThreadedTaskRunner",
            "CommitData",
        ],
        "functions": [],
        "notes": "Task management and threading"
    },
    
    "accessibility/tree.py": {
        "source": "lab15.py and lab14.py",
        "classes": [
            "AccessibilityNode",
            "FrameAccessibilityNode",
        ],
        "functions": [
            "speak_text",
        ],
        "notes": "Accessibility tree with frame support"
    },
    
    "browser/frame.py": {
        "source": "lab15.py",
        "classes": [
            "Frame",
        ],
        "functions": [],
        "notes": "Frame class for main document and iframes"
    },
    
    "browser/tab.py": {
        "source": "lab15.py",
        "classes": [
            "Tab",
        ],
        "functions": [],
        "notes": "Tab class with frame management"
    },
    
    "browser/chrome.py": {
        "source": "lab14.py",
        "classes": [
            "Chrome",
        ],
        "functions": [],
        "notes": "Browser UI (address bar, tabs, back button)"
    },
    
    "browser/browser.py": {
        "source": "lab15.py and lab14.py",
        "classes": [
            "Browser",
        ],
        "functions": [
            "mainloop",
        ],
        "notes": "Main browser class with event loop"
    },
}

def print_extraction_guide():
    """Print a guide for extracting code."""
    print("=" * 80)
    print("CODE EXTRACTION GUIDE")
    print("=" * 80)
    print()
    
    for target_file, info in EXTRACTION_MAP.items():
        print(f"\n📄 {target_file}")
        print(f"   Source: {info['source']}")
        
        if info['classes']:
            print(f"   Classes to extract:")
            for cls in info['classes']:
                print(f"      - {cls}")
        
        if info.get('functions'):
            print(f"   Functions to extract:")
            for func in info['functions']:
                print(f"      - {func}")
        
        if info.get('globals'):
            print(f"   Global variables:")
            for glob in info['globals']:
                print(f"      - {glob}")
        
        if info.get('notes'):
            print(f"   Notes: {info['notes']}")
    
    print("\n" + "=" * 80)
    print("EXTRACTION STEPS")
    print("=" * 80)
    print("""
1. For each file:
   a. Find the final @patch version of each class in lab15.py
   b. Copy the class definition (remove @wbetools.patch decorator)
   c. Update imports to use standalone_browser modules
   d. Add type hints to method signatures
   e. Add comprehensive docstrings
   
2. Module dependencies (implement in this order):
   1. graphics (no dependencies on other incomplete modules)
   2. layout (depends on graphics)
   3. threading (standalone)
   4. javascript (depends on layout, graphics)
   5. accessibility (depends on layout)
   6. browser (depends on all above)

3. Testing strategy:
   - Test each module independently as you implement it
   - Use pytest fixtures for common setup
   - Mock external dependencies (network, GPU)
   
4. Common changes needed:
   - Replace wbetools.* imports with utils.config.*
   - Replace lab*.py imports with standalone_browser.* imports
   - Remove all @wbetools decorators
   - Add proper __init__.py imports
   - Use importlib.resources for assets
    """)

def generate_skeleton(target_file):
    """Generate a skeleton file with imports and class stubs."""
    info = EXTRACTION_MAP.get(target_file)
    if not info:
        print(f"Unknown file: {target_file}")
        return
    
    # Generate file content
    lines = []
    lines.append(f'"""')
    lines.append(f'{target_file.split("/")[1][:-3].title()} module.')
    lines.append(f'Extracted from {info["source"]}')
    lines.append(f'"""')
    lines.append('')
    lines.append('# TODO: Add necessary imports')
    lines.append('')
    
    for cls in info.get('classes', []):
        lines.append(f'class {cls}:')
        lines.append(f'    """TODO: Extract from {info["source"]}"""')
        lines.append(f'    pass')
        lines.append('')
    
    for func in info.get('functions', []):
        lines.append(f'def {func}():')
        lines.append(f'    """TODO: Extract from {info["source"]}"""')
        lines.append(f'    pass')
        lines.append('')
    
    for glob in info.get('globals', []):
        lines.append(f'{glob} = None  # TODO: Extract from {info["source"]}')
        lines.append('')
    
    return '\n'.join(lines)

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "skeleton":
        # Generate skeleton for a specific file
        if len(sys.argv) > 2:
            content = generate_skeleton(sys.argv[2])
            if content:
                print(content)
        else:
            print("Usage: python extraction_guide.py skeleton <target_file>")
            print("Example: python extraction_guide.py skeleton graphics/commands.py")
    else:
        # Print the guide
        print_extraction_guide()
