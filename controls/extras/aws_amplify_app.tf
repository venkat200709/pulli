resource "aws_amplify_app" "site" {
  name = "site"

  build_spec = yamlencode({
    version = 1
    frontend = {
      phases = {
        preBuild = { commands = ["npm ci"] }
        build    = { commands = ["npm run build"] }
      }
      artifacts = { baseDirectory = "dist", files = ["**/*"] }
    }
  })
}
