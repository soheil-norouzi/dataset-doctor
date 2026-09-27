from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.columns import Columns
from rich.text import Text
from rich import box
from pathlib import Path


def print_analysis_report(console: Console, file_info, result):
    """Print a detailed analysis report for a file."""
    
    console.print(f"\n{'='*60}")
    console.print(f"[bold]{file_info.path.name}[/bold] ({result.file_type})")
    console.print(f"{'='*60}")
    
    details = result.details
    
    if "error" in details:
        console.print(f"[red]Error: {details['error']}[/red]")
        return
    
    # Print based on file type
    if result.file_type == "CSV":
        print_csv_report(console, details)
    elif result.file_type == "JSON":
        print_json_report(console, details)
    elif result.file_type == "Image":
        print_image_report(console, details)
    elif result.file_type == "NumPy":
        print_numpy_report(console, details)
    else:
        console.print(details)


def print_csv_report(console: Console, details):
    """Print CSV analysis report."""
    
    # Summary table
    summary_table = Table(title="Summary", box=box.ROUNDED)
    summary_table.add_column("Metric", style="cyan")
    summary_table.add_column("Value", style="green")
    
    summary_table.add_row("Rows", f"{details['rows']:,}")
    summary_table.add_row("Columns", str(details['columns']))
    summary_table.add_row("Missing Values", f"{details['missing_values']:,} ({details['missing_pct']}%)")
    summary_table.add_row("Duplicate Rows", f"{details['duplicate_rows']:,} ({details['duplicate_pct']}%)")
    summary_table.add_row("Memory Usage", f"{details['memory_bytes'] / (1024*1024):.2f} MB")
    
    console.print(summary_table)
    
    # Column details
    if 'columns' in details:
        col_table = Table(title="Column Analysis", box=box.ROUNDED)
        col_table.add_column("Column", style="cyan")
        col_table.add_column("Type", style="magenta")
        col_table.add_column("Missing", style="red")
        col_table.add_column("Unique", style="green")
        col_table.add_column("Stats", style="yellow")
        
        for col_name, col_info in details['columns'].items():
            stats_parts = []
            if 'min' in col_info and col_info['min'] is not None:
                stats_parts.append(f"min={col_info['min']:.2f}" if isinstance(col_info['min'], float) else f"min={col_info['min']}")
                stats_parts.append(f"max={col_info['max']:.2f}" if isinstance(col_info['max'], float) else f"max={col_info['max']}")
                stats_parts.append(f"mean={col_info['mean']:.2f}" if isinstance(col_info['mean'], float) else f"mean={col_info['mean']}")
                stats_parts.append(f"std={col_info['std']:.2f}" if isinstance(col_info['std'], float) else f"std={col_info['std']}")
            elif 'avg_length' in col_info:
                stats_parts.append(f"avg_len={col_info['avg_length']}")
                stats_parts.append(f"range=[{col_info['min_length']}-{col_info['max_length']}]")
            
            col_table.add_row(
                col_name,
                col_info['dtype'],
                f"{col_info['missing']} ({col_info['missing_pct']}%)",
                str(col_info['unique']),
                " | ".join(stats_parts) if stats_parts else "-"
            )
        
        console.print(col_table)


def print_json_report(console: Console, details):
    """Print JSON analysis report."""
    
    summary_table = Table(title="Summary", box=box.ROUNDED)
    summary_table.add_column("Metric", style="cyan")
    summary_table.add_column("Value", style="green")
    
    summary_table.add_row("Records", f"{details['records']:,}")
    summary_table.add_row("Format", details['format'])
    summary_table.add_row("Fields", str(details['fields']))
    summary_table.add_row("Missing Values", f"{details['missing_values']:,} ({details['missing_pct']}%)")
    summary_table.add_row("Nested Fields", str(details['nested_fields']))
    summary_table.add_row("Max Nesting Depth", str(details['max_nesting_depth']))
    
    console.print(summary_table)
    
    if 'fields' in details:
        col_table = Table(title="Field Analysis", box=box.ROUNDED)
        col_table.add_column("Field", style="cyan")
        col_table.add_column("Type", style="magenta")
        col_table.add_column("Missing", style="red")
        col_table.add_column("Unique", style="green")
        col_table.add_column("Stats", style="yellow")
        
        for field_name, field_info in details['fields'].items():
            stats_parts = []
            if 'min' in field_info and field_info['min'] is not None:
                stats_parts.append(f"min={field_info['min']:.2f}")
                stats_parts.append(f"max={field_info['max']:.2f}")
                stats_parts.append(f"mean={field_info['mean']:.2f}")
            elif 'avg_length' in field_info:
                stats_parts.append(f"avg_len={field_info['avg_length']}")
                stats_parts.append(f"range=[{field_info['min_length']}-{field_info['max_length']}]")
            
            col_table.add_row(
                field_name,
                field_info['dtype'],
                f"{field_info['missing']} ({field_info['missing_pct']}%)",
                str(field_info['unique']),
                " | ".join(stats_parts) if stats_parts else "-"
            )
        
        console.print(col_table)


def print_image_report(console: Console, details):
    """Print image analysis report."""
    
    summary_table = Table(title="Image Properties", box=box.ROUNDED)
    summary_table.add_column("Property", style="cyan")
    summary_table.add_column("Value", style="green")
    
    summary_table.add_row("Dimensions", f"{details['width']} x {details['height']}")
    summary_table.add_row("Megapixels", f"{details['megapixels']}")
    summary_table.add_row("Aspect Ratio", f"{details['aspect_ratio']}:1")
    summary_table.add_row("Mode", details['mode'])
    summary_table.add_row("Format", details['format'] or "Unknown")
    summary_table.add_row("Has Alpha", "Yes" if details['has_alpha'] else "No")
    summary_table.add_row("Is Grayscale", "Yes" if details['is_grayscale'] else "No")
    
    console.print(summary_table)
    
    # Channel stats
    if 'channels' in details:
        chan_table = Table(title="Channel Statistics", box=box.ROUNDED)
        chan_table.add_column("Channel", style="cyan")
        chan_table.add_column("Min", style="red")
        chan_table.add_column("Max", style="green")
        chan_table.add_column("Mean", style="yellow")
        chan_table.add_column("Std", style="magenta")
        chan_table.add_column("Median", style="blue")
        
        for ch_name, ch_stats in details['channels'].items():
            chan_table.add_row(
                ch_name,
                str(ch_stats['min']),
                str(ch_stats['max']),
                f"{ch_stats['mean']:.1f}",
                f"{ch_stats['std']:.1f}",
                f"{ch_stats['median']:.1f}"
            )
        
        console.print(chan_table)
    
    # Luminance
    if 'luminance' in details:
        lum = details['luminance']
        console.print(f"\n[bold]Luminance:[/bold] mean={lum['mean']:.1f}, std={lum['std']:.1f}, range=[{lum['min']:.1f}-{lum['max']:.1f}]")
    
    # Alpha info
    if details.get('alpha'):
        alpha = details['alpha']
        console.print(f"[bold]Alpha:[/bold] transparent={alpha['transparent_pixels']:,}, opaque={alpha['opaque_pixels']:,}, mean={alpha['mean']:.1f}")


def print_numpy_report(console: Console, details):
    """Print NumPy analysis report."""
    
    console.print(f"[bold]Format:[/bold] {details['format']}")
    console.print(f"[bold]Arrays:[/bold] {len(details['arrays'])}")
    
    for arr_name, arr_info in details['arrays'].items():
        console.print(f"\n[cyan]Array: {arr_name}[/cyan]")
        
        if 'error' in arr_info:
            console.print(f"  [red]Error: {arr_info['error']}[/red]")
            continue
        
        arr_table = Table(box=box.ROUNDED)
        arr_table.add_column("Property", style="cyan")
        arr_table.add_column("Value", style="green")
        
        arr_table.add_row("Shape", str(arr_info['shape']))
        arr_table.add_row("Dtype", arr_info['dtype'])
        arr_table.add_row("Dimensions", str(arr_info['ndim']))
        arr_table.add_row("Size", f"{arr_info['size']:,}")
        arr_table.add_row("Memory", f"{arr_info['nbytes'] / (1024*1024):.2f} MB")
        
        console.print(arr_table)
        
        if 'min' in arr_info and arr_info['min'] is not None:
            stat_table = Table(title="Statistics", box=box.ROUNDED)
            stat_table.add_column("Metric", style="cyan")
            stat_table.add_column("Value", style="green")
            
            stat_table.add_row("Min", f"{arr_info['min']:.4f}")
            stat_table.add_row("Max", f"{arr_info['max']:.4f}")
            stat_table.add_row("Mean", f"{arr_info['mean']:.4f}")
            stat_table.add_row("Std", f"{arr_info['std']:.4f}")
            stat_table.add_row("Median", f"{arr_info['median']:.4f}")
            
            if 'percentiles' in arr_info:
                for p_name, p_val in arr_info['percentiles'].items():
                    stat_table.add_row(p_name.upper(), f"{p_val:.4f}")
            
            console.print(stat_table)
        
        # Special values for floats
        if 'nan_count' in arr_info:
            special_table = Table(title="Special Values", box=box.ROUNDED)
            special_table.add_column("Type", style="cyan")
            special_table.add_column("Count", style="red")
            
            special_table.add_row("NaN", f"{arr_info['nan_count']:,}")
            special_table.add_row("Inf", f"{arr_info['inf_count']:,}")
            special_table.add_row("+Inf", f"{arr_info['pos_inf_count']:,}")
            special_table.add_row("-Inf", f"{arr_info['neg_inf_count']:,}")
            special_table.add_row("Zeros", f"{arr_info['zero_count']:,}")
            special_table.add_row("Negative", f"{arr_info['negative_count']:,}")
            
            console.print(special_table)