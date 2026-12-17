
import pygame
import random

pygame.init()
screen = pygame.display.set_mode((800, 600))
clock = pygame.time.Clock()
particles = []

running = True
while running:
    screen.fill((15, 15, 25))
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    # Spawn a particle at the current mouse position
    mx, my = pygame.mouse.get_pos()
    particles.append([[mx, my], [random.uniform(-1, 1), random.uniform(-1, 1)], random.randint(4, 8)])

    # Update and draw particles
    for p in particles[:]:
        p[0][0] += p[1][0]  # Move X
        p[0][1] += p[1][1]  # Move Y
        p[2] -= 0.15        # Shrink radius
        if p[2] <= 0:
            particles.remove(p)
        else:
            pygame.draw.circle(screen, (0, 200, 255), (int(p[0][0]), int(p[0][1])), int(p[2]))

    pygame.display.flip()
    clock.tick(60)

pygame.quit()