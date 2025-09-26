import pygame
import pandas as pd
import os
import sys

# ---------------- PARAMETERS ----------------
SCREEN_WIDTH, SCREEN_HEIGHT = 1920, 1080
GRID_COLS, GRID_ROWS = 5, 3
CELL_PADDING = 10
FONT_SIZE = 24
SMALL_FONT_SIZE = 18
typing_page = False
typed_page_str = ""

merge_mode = False          # toggle merge mode
merge_source_cluster = None # cluster you want to merge from
merge_target_cluster = None # cluster you want to merge into
merge_button_rect = pygame.Rect(SCREEN_WIDTH//2 - 80, SCREEN_HEIGHT-130, 160, 50)

merge_mode = False
typed_merge_str = ""

# ---------------- DATAFRAME ----------------
ROOT_DIR = "..\\..\\cleanup\\noRover\\"
CAMERA_DIRECTORIES = ["MCZ_LEFT"]
dir=CAMERA_DIRECTORIES[0]
image_dir = os.path.abspath(os.path.join(ROOT_DIR, dir))
print("Checking directory:", image_dir)
if not os.path.exists(image_dir): 
    print("Directory does not exist!")

DATA_CSV = "..\\dataPreparation\\outputs\\image_clusters.csv"
IMAGES_DIR = image_dir

df = pd.read_csv(DATA_CSV)
CLEAN_CSV = "clean_csv.csv"
if not os.path.exists(CLEAN_CSV): df.to_csv(CLEAN_CSV, index=False)
else: df = pd.read_csv(CLEAN_CSV)


# ---------------- PYGAME SETUP ----------------
pygame.init()
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
pygame.display.set_caption("Cluster Image Review")
font = pygame.font.SysFont(None, FONT_SIZE)
small_font = pygame.font.SysFont(None, SMALL_FONT_SIZE)
clock = pygame.time.Clock()

# ---------------- DATA STRUCTURES ----------------
clusters = sorted(df['cluster'].unique())
cluster_images = {c: df[df['cluster']==c]['filename'].tolist() for c in clusters}
selected_images = set()

current_cluster_idx = 0
current_page_idx = 0
images_per_page = GRID_COLS * GRID_ROWS

# ---------------- HELPER FUNCTIONS ----------------
def load_image(fname, max_w, max_h):
    img_path = os.path.join(IMAGES_DIR, fname)  # full path
    try:
        img = pygame.image.load(img_path)
        img_rect = img.get_rect()
        scale = min(max_w / img_rect.width, max_h / img_rect.height)
        img = pygame.transform.smoothscale(img, (int(img_rect.width * scale), int(img_rect.height * scale)))
        return img
    except:
        # Placeholder if image not found
        surf = pygame.Surface((max_w, max_h))
        surf.fill((50, 50, 50))
        return surf
    

# Calculate cell size
cell_w = (SCREEN_WIDTH - (GRID_COLS + 1) * CELL_PADDING) / GRID_COLS
cell_h = (SCREEN_HEIGHT - 150 - (GRID_ROWS + 1) * CELL_PADDING) / GRID_ROWS  # reserve 150px for headers/button

# Confirm button
confirm_rect = pygame.Rect(SCREEN_WIDTH//2 - 80, SCREEN_HEIGHT-70, 160, 50)


# ---------------- MAIN LOOP ----------------
running = True
while running:
    screen.fill((30,30,30))
    cluster = int(clusters[current_cluster_idx])
    images = cluster_images.get(cluster, [])

    images = cluster_images[cluster]
    total_pages = (len(images) - 1) // images_per_page + 1
    start_idx = current_page_idx * images_per_page
    end_idx = min(start_idx + images_per_page, len(images))
    page_images = images[start_idx:end_idx]

    # Draw headers
    header_text = font.render(f"Cluster {cluster} ({current_cluster_idx+1}/{len(clusters)}) Page {current_page_idx+1}/{total_pages}", True, (255,255,255))
    screen.blit(header_text, (20,20))

    if typing_page:
        typing_text = font.render(f"Go to page: {typed_page_str}", True, (255,255,0))
        screen.blit(typing_text, (20, 50))
    else:
        prompt_text = font.render("Press a number to jump to a page", True, (180, 180, 180))
        screen.blit(prompt_text, (20, 50))



    # Draw confirm button
    pygame.draw.rect(screen, (0,128,0), confirm_rect)
    confirm_text = font.render("CONFIRM", True, (255,255,255))
    screen.blit(confirm_text, (confirm_rect.x + 20, confirm_rect.y + 10))

    # Merge mode indicator
    merge_text = font.render(f"Merge mode: {'ON' if merge_mode else 'OFF'}", True, (255,255,255))
    screen.blit(merge_text, (20, SCREEN_HEIGHT-130))

    if merge_mode:
        prompt_text = font.render("Type source cluster, ENTER, then target cluster, ENTER", True, (255,200,0))
        screen.blit(prompt_text, (20, SCREEN_HEIGHT-100))
        typed_text = font.render(f"Input: {typed_merge_str}", True, (255,255,0))
        screen.blit(typed_text, (20, SCREEN_HEIGHT-70))

    # Draw images
    rect_mapping = []  # store tuples of (filename, rect) for clicks
    for i, fname in enumerate(page_images):
        row = i // GRID_COLS
        col = i % GRID_COLS
        x = CELL_PADDING + col * (cell_w + CELL_PADDING)
        y = 80 + CELL_PADDING + row * (cell_h + CELL_PADDING)

        img_surf = load_image(fname, cell_w, cell_h - 30)  # leave space for label
        img_rect = img_surf.get_rect(topleft=(x,y))
        screen.blit(img_surf, img_rect.topleft)

        # Draw filename
        name_surf = small_font.render(fname, True, (255,255,0))
        screen.blit(name_surf, (x, y + cell_h - 25))

        # Draw red border if selected
        if fname in selected_images:
            pygame.draw.rect(screen, (255,0,0), img_rect, 5)

        rect_mapping.append((fname, img_rect))  # save rect for click detection

    pygame.display.flip()

    # ---------------- EVENT HANDLING ----------------
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.KEYDOWN:
            mods = pygame.key.get_mods()

            # ---- Navigation ----
            if event.key == pygame.K_ESCAPE:
                running = False
            # Toggle merge mode
            elif event.key == pygame.K_m:
                merge_mode = not merge_mode
                merge_source_cluster = None
                merge_target_cluster = None
                typed_merge_str = ""
                print("Merge mode", "ON" if merge_mode else "OFF")

            elif merge_mode:
                if event.key == pygame.K_RETURN and typed_merge_str.isdigit():
                    cluster_num = int(typed_merge_str)
                    typed_merge_str = ""

                    if merge_source_cluster is None:
                        merge_source_cluster = cluster_num
                        print("Source cluster set to", merge_source_cluster)
                    else:
                        merge_target_cluster = cluster_num
                        print("Target cluster set to", merge_target_cluster)

                        # Perform merge
                        if merge_source_cluster in df['cluster'].values and merge_target_cluster in df['cluster'].values:
                            # Update dataframe
                            df.loc[df['cluster'] == merge_source_cluster, 'cluster'] = merge_target_cluster

                            # Update cluster_images dict
                            source_images = cluster_images.get(merge_source_cluster, [])
                            cluster_images.setdefault(merge_target_cluster, []).extend(source_images)
                            cluster_images.pop(merge_source_cluster, None)  # remove source

                            # Save CSV
                            df.to_csv(CLEAN_CSV, index=False)
                            print(f"Merged {merge_source_cluster} -> {merge_target_cluster} and updated {CLEAN_CSV}")

                            # Update clusters list for navigation
                            clusters = sorted(cluster_images.keys())
                            # Move current_cluster_idx to the merged cluster
                            if merge_target_cluster in clusters:
                                current_cluster_idx = clusters.index(merge_target_cluster)
                            else:
                                current_cluster_idx = 0

                        # Reset for next merge
                        merge_source_cluster = None
                        merge_target_cluster = None


                elif event.key == pygame.K_BACKSPACE:
                    typed_merge_str = typed_merge_str[:-1]

                elif event.unicode.isdigit():
                    typed_merge_str += event.unicode
            
            elif event.key in [pygame.K_RIGHT, pygame.K_LEFT]:
                direction = 1 if event.key == pygame.K_RIGHT else -1
                mods = pygame.key.get_mods()

                if mods & pygame.KMOD_SHIFT:
                    # ---- Move selected images to adjacent cluster ----
                    if selected_images:
                        current_cluster_id = clusters[current_cluster_idx]
                        target_idx = current_cluster_idx + direction

                        # Skip if out of bounds
                        if 0 <= target_idx < len(clusters):
                            target_cluster_id = clusters[target_idx]
                            print(f"Moving {len(selected_images)} images to cluster {target_cluster_id}")

                            # Update DataFrame
                            df.loc[df['filename'].isin(selected_images), 'cluster'] = target_cluster_id

                            # Update cluster_images
                            cluster_images.setdefault(target_cluster_id, []).extend(selected_images)
                            for fname in selected_images:
                                if fname in cluster_images[current_cluster_id]:
                                    cluster_images[current_cluster_id].remove(fname)

                            # Remove empty cluster from cluster_images
                            if not cluster_images[current_cluster_id]:
                                del cluster_images[current_cluster_id]

                            # Save CSV
                            df.to_csv(CLEAN_CSV, index=False)
                            print(f"Updated {CLEAN_CSV}")

                            # Clear selection
                            selected_images.clear()

                            # Rebuild cluster list sorted by ID
                            clusters = sorted(cluster_images.keys())

                            # Update current index safely
                            if current_cluster_id in clusters:
                                current_cluster_idx = clusters.index(current_cluster_id)
                            else:
                                # Move to nearest valid cluster
                                current_cluster_idx = min(max(0, target_idx), len(clusters) - 1)

                else:
                    # ---- Normal cluster navigation ----
                    target_idx = current_cluster_idx + direction
                    if 0 <= target_idx < len(clusters):
                        current_cluster_idx = target_idx
                        current_page_idx = 0  # reset page


            elif event.key == pygame.K_RIGHT:
                    # Move to next cluster
                    if current_cluster_idx < len(clusters) - 1:
                        current_cluster_idx += 1
                        current_page_idx = 0  # reset page when changing cluster
                    

            elif event.key == pygame.K_LEFT:
                    # Move to previous cluster
                    if current_cluster_idx > 0:
                        current_cluster_idx -= 1
                        current_page_idx = 0  # reset page when changing cluster

            
                    


            # ---- Typed page input ----
            elif event.key == pygame.K_RETURN:
                if typing_page and typed_page_str.isdigit():
                    cluster_num = int(typed_page_str) - 1  # convert to 0-indexed
                    if 0 <= cluster_num < len(clusters):
                        current_cluster_idx = cluster_num
                        current_page_idx = 0  # reset to first page of the cluster
                    typed_page_str = ""
                    typing_page = False

            elif event.key == pygame.K_BACKSPACE:
                if typing_page:
                    typed_page_str = typed_page_str[:-1]
            elif event.unicode.isdigit():
                if not typing_page:
                    typing_page = True
                    typed_page_str = ""
                typed_page_str += event.unicode

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            
            # ---- Confirm button ----
            if confirm_rect.collidepoint(mx, my):
                if selected_images:
                    # Prepare DataFrame of selections
                    confirmed = [(f, df[df['filename'] == f]['cluster'].values[0]) for f in selected_images]
                    out_df = pd.DataFrame(confirmed, columns=['filename', 'cluster'])

                    # Save CSV log
                    out_path = os.path.join("confirmed_selections.csv")
                    if os.path.exists(out_path):
                        out_df.to_csv(out_path, mode='a', index=False, header=False)
                    else:
                        out_df.to_csv(out_path, index=False)

                    print("Confirmed selections:\n", out_df)

                    # Remove confirmed images from cluster_images
                    for f, _ in confirmed:
                        for cl in cluster_images:
                            if f in cluster_images[cl]:
                                cluster_images[cl].remove(f)

                    selected_images.clear()

            # ---- Image selection ----
            else:
                for fname, rect in rect_mapping:
                    if rect.collidepoint(mx, my):
                        if fname in selected_images:
                            selected_images.remove(fname)
                        else:
                            selected_images.add(fname)


    clock.tick(30)

pygame.quit()
