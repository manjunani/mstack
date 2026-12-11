export function ProjectMenu() {
  return (
    <Menu>
      <MenuItem onClick={archive}>Archive project</MenuItem>
      <MenuItem onClick={rename}>{t("Rename project")}</MenuItem>
      <MenuItem onClick={share}>Share</MenuItem>
    </Menu>
  );
}
